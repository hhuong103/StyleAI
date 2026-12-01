import hashlib

from app.modules.vell.wardrobe import consult_wardrobe

from pydantic import ValidationError
from sqlalchemy import select

from app.core.errors import AppError
from app.db.models import Color, Occasion, Style, TryOnJob, Variant
from app.modules.catalog.repository import ProductRepository, price_of
from app.modules.catalog.service import safe_media_path
from app.modules.vell import conversation_service as memory
from app.modules.vell import domain_service as domain
from app.modules.vell.bound_runtime import submit_bound_job
from app.modules.vell.conversation_schemas import ContextAction, ConversationPatch
from app.modules.vell.domain_models import (
    Composition,
    CompositionItem,
    JobBinding,
    ModelPreset,
    SavedOutfit,
)
from app.modules.vell.domain_schemas import BoundTryOnInput, RecommendationInput
from app.modules.vell.schemas import TryOnResult


def finish(db, row, status, **data):
    return {"status": status, **data, "conversation": memory.snapshot(db, row)}


def catalog_ref(db, row, index=None):
    ref = memory.resolve(db, row, index)
    if ref["source"] != "catalog":
        return ref, None
    return ref, domain.owned(db, Composition, ref["id"], row.user_id)


def items_for(db, outfit):
    return list(
        db.scalars(
            select(CompositionItem)
            .where(CompositionItem.outfit_id == outfit.id)
            .order_by(CompositionItem.slot)
        )
    )


def eligible_item(db, item):
    product = ProductRepository(db).get(item.product_id)
    variant = db.get(Variant, item.variant_id)
    url = domain.verified_url(db, product)
    if (
        not variant
        or variant.product_id != product.id
        or not variant.active
        or not variant.available
        or not url
    ):
        raise AppError(
            409, "PRODUCT_UNAVAILABLE", "Sản phẩm, biến thể hoặc chứng thực URL không còn hợp lệ."
        )
    return product, variant, url


def select_model(db, row, args, user, key):
    query = select(ModelPreset)
    if args.model_id:
        query = query.where(ModelPreset.id == str(args.model_id))
    if args.model_name:
        query = query.where(ModelPreset.name == args.model_name)
    if args.presentation:
        query = query.where(ModelPreset.presentation == args.presentation)
    target = db.scalar(query.order_by(ModelPreset.name, ModelPreset.id).limit(1))
    if target is None:
        raise AppError(404, "MODEL_NOT_FOUND", "Không có người mẫu phù hợp trong danh sách VELL.")
    saved = memory.patch(
        db,
        row,
        ConversationPatch(
            version=row.version,
            model_id=target.id,
            fashion_preferences={
                "model_name": target.name,
                "model_presentation": target.presentation,
            },
        ),
    )
    return {
        "status": "model_selected",
        "model": domain.model_data(target),
        "conversation": saved,
        "selection_policy": "exact_selector_or_first_registered_name_for_presentation",
    }


def recommend_outfits(db, row, args, user, key):
    prefs = row.fashion_preferences
    style = args.style or (prefs.get("style") or "").upper()
    budget = args.budget_max_vnd
    if budget is None and prefs.get("currency") == "VND":
        budget = prefs.get("budget_max")
    if not budget or not style:
        return finish(
            db,
            row,
            "clarification_required",
            missing_fields=[
                field
                for field, missing in [("style", not style), ("budget_max_vnd", not budget)]
                if missing
            ],
            message="Ask only the first missing field. Do not invent a budget or convert currencies implicitly.",
        )
    if not db.scalar(
        select(Occasion.code).where(Occasion.code == args.occasion, Occasion.active.is_(True))
    ) or not db.scalar(select(Style.code).where(Style.code == style, Style.active.is_(True))):
        raise AppError(
            422, "TAXONOMY_INVALID", "Hoàn cảnh/phong cách phải lấy từ taxonomy hiện có."
        )
    color_values = (
        args.preferred_colors
        if "preferred_colors" in args.model_fields_set
        else (prefs.get("colors") or [])
    )
    colors = []
    active_colors = list(db.scalars(select(Color).where(Color.active.is_(True))))
    for value in color_values:
        matched = next(
            (
                color.code
                for color in active_colors
                if color.code == value.upper() or color.label.casefold() == value.casefold()
            ),
            None,
        )
        if not matched:
            return finish(
                db,
                row,
                "clarification_required",
                missing_fields=["color_code"],
                message="Map the stated color to the returned color taxonomy; do not silently ignore it.",
            )
        colors.append(matched)
    studio = memory.studio_for(db, row)
    body = RecommendationInput(
        session_id=studio.id,
        occasion=args.occasion,
        style=style,
        budget_max_vnd=int(budget),
        preferred_colors=colors,
    )
    response = domain.recommend_outfits(db, user, body)
    row.recommended_outfits = [
        {"id": outfit["outfit_id"], "source": "catalog", "label": outfit["name"]}
        for outfit in response["outfits"]
    ]
    row.fashion_preferences = {
        **prefs,
        "occasion": args.occasion,
        "style": style,
        "budget_max": budget,
        "currency": "VND",
        "colors": colors,
    }
    row.conversation_state = {
        **row.conversation_state,
        "recommendation_source": "advisor",
        "view_category": "all",
    }
    if row.recommended_outfits:
        memory.select_reference(db, row, row.recommended_outfits[0], studio)
    row.version += 1
    db.flush()
    recommendation = None
    if response["outfits"]:
        outfit = response["outfits"][0]
        products = [garment["product"] for garment in outfit["garments"]]
        color_match = next((product for product in products if product["color"] in colors), None)
        product = color_match or products[0]
        occasion = args.occasion.replace("_", " ").lower()
        fit = (
            f"Its catalog color, {product['color'].replace('_', ' ').lower()}, matches your preference."
            if color_match
            else f"That piece is part of a catalog outfit matched to your {occasion} request."
        )
        recommendation = (
            f"I'd suggest {outfit['name']}, which includes {product['name']}. {fit} "
            f"The catalog total is {outfit['total_price_vnd']:,} VND, within your budget."
        )
        if colors and not color_match:
            recommendation += " I couldn't confirm your requested color in this outfit."
    return finish(
        db,
        row,
        "recommended" if row.recommended_outfits else "no_verified_outfits",
        outfits=response["outfits"],
        recommendation_text=recommendation,
        diagnostics=response["diagnostics"],
        selected_by_default=bool(row.recommended_outfits),
        message="Recommendations use eligible catalog compositions. No inference or product purchase was performed.",
    )


def start_virtual_tryon(db, row, args, user, key):
    studio = memory.studio_for(db, row)
    domain.model(db, studio.model_id)
    ref, outfit = catalog_ref(db, row, args.outfit_index)
    if outfit is None:
        return finish(
            db,
            row,
            "catalog_selection_required",
            message="Illustrative outfit cards cannot be submitted as real garment references.",
        )
    active = db.get(TryOnJob, studio.active_job_id) if studio.active_job_id else None
    if active and active.status in {"QUEUED", "RUNNING"}:
        if studio.outfit_id != outfit.id:
            return finish(
                db,
                row,
                "blocked",
                code="STUDIO_BUSY",
                message="Another outfit's try-on is still running. Do not switch or cancel it silently.",
            )
        return finish(
            db,
            row,
            "already_running",
            job_id=active.id,
            job_status=active.status,
            generation_complete=False,
        )
    memory.select_reference(db, row, ref, studio)
    job = submit_bound_job(
        db,
        user.id,
        BoundTryOnInput(
            session_id=studio.id,
            session_version=studio.version,
            consent_external_processing=args.consent_external_processing,
        ),
        key,
    )
    row.version += 1
    db.flush()
    return finish(
        db,
        row,
        "submitted",
        job_id=job.id,
        job_status=job.status,
        generation_complete=False,
        message="Job acknowledged. Poll the owned job status; do not claim a generated result merely from submission.",
    )


def replace_garment(db, row, args, user, key):
    if not args.color_code:
        return finish(
            db,
            row,
            "clarification_required",
            missing_fields=["color_code"],
            message="Ask what color or which returned replacement the user wants; no garment changed.",
        )
    result = memory.act(
        db,
        row,
        ContextAction(
            version=row.version, action="edit_garment", **args.model_dump(exclude_unset=True)
        ),
    )
    return result


def get_outfit_price(db, row, args, user, key):
    _, outfit = catalog_ref(db, row, args.outfit_index)
    if outfit is None:
        return finish(
            db,
            row,
            "price_unavailable",
            message="This is an illustrative outfit without verified catalog prices. Do not quote an invented amount.",
        )
    items = []
    for item in items_for(db, outfit):
        product, variant, _ = eligible_item(db, item)
        items.append(
            {
                "slot": item.slot,
                "product_id": product.id,
                "variant_id": variant.id,
                "name": product.name,
                "price_vnd": price_of(product, variant),
            }
        )
    return finish(
        db,
        row,
        "price_ready",
        outfit_id=outfit.id,
        items=items,
        total_price_vnd=sum(item["price_vnd"] for item in items),
        currency="VND",
        source="catalog_snapshot",
        live_merchant_price_verified=False,
    )


def get_product_link(db, row, args, user, key):
    _, outfit = catalog_ref(db, row, args.outfit_index)
    if outfit is None:
        return finish(
            db,
            row,
            "verified_link_unavailable",
            message="No verified product identity for this illustrative garment. Never invent a purchase URL.",
        )
    item = next((item for item in items_for(db, outfit) if item.slot == args.slot), None)
    if item is None:
        raise AppError(
            422, "GARMENT_SLOT_NOT_PRESENT", "Outfit không có garment slot được yêu cầu."
        )
    product, variant, url = eligible_item(db, item)
    return finish(
        db,
        row,
        "link_ready",
        product={
            "id": product.id,
            "variant_id": variant.id,
            "name": product.name,
            "url": url,
            "verification_method": "ADMIN_ATTESTATION",
            "live_stock_verified": False,
        },
        message="Show the verified product link. No purchase or payment has been made.",
    )


def saved_data(row):
    return {
        "saved_outfit_id": row.id,
        "name": row.name,
        "model_id": row.model_id,
        "model_asset_version": row.model_asset_version,
        "reference": {
            "id": row.outfit_id or row.illustrative_id,
            "source": "catalog" if row.outfit_id else "illustrative",
        },
    }


def save_outfit(db, row, args, user, key):
    ref, outfit = catalog_ref(db, row, args.outfit_index)
    studio = memory.studio_for(db, row)
    preset = domain.model(db, studio.model_id)
    query = select(SavedOutfit).where(
        SavedOutfit.user_id == user.id,
        SavedOutfit.model_id == preset.id,
        SavedOutfit.outfit_id == ref["id"] if outfit else SavedOutfit.illustrative_id == ref["id"],
    )
    saved = db.scalar(query)
    if saved is None:
        saved = SavedOutfit(
            user_id=user.id,
            model_id=preset.id,
            model_asset_version=preset.asset_version,
            outfit_id=outfit.id if outfit else None,
            illustrative_id=None if outfit else ref["id"],
            name=args.name or (outfit.name if outfit else f"{preset.name} · {ref['id']}"),
        )
        db.add(saved)
        db.flush()
    return finish(
        db,
        row,
        "saved",
        saved_outfit=saved_data(saved),
        saved_kind="outfit_selection",
        message="Outfit selection saved; this does not assert that an AI image was generated.",
    )


HANDLERS = {
    "consult_wardrobe": consult_wardrobe,
    "select_model": select_model,
    "recommend_outfits": recommend_outfits,
    "start_virtual_tryon": start_virtual_tryon,
    "replace_garment": replace_garment,
    "get_outfit_price": get_outfit_price,
    "get_product_link": get_product_link,
    "save_outfit": save_outfit,
}


def execute(db, row, body, user, key):
    memory.check_version(row, body.version)
    studio = memory.studio_for(db, row, lock=True)
    if studio.version != body.studio_version:
        raise AppError(
            409,
            "STUDIO_VERSION_CONFLICT",
            "Studio đã thay đổi. Không thực hiện lệnh vào lựa chọn cũ.",
        )
    response = HANDLERS[body.command.name](db, row, body.command.arguments, user, key)
    domain.audit(
        db,
        user.id,
        "VOICE_" + body.command.name.upper(),
        row.id,
        {"command_id": str(key), "status": response["status"]},
    )
    return {"command": body.command.name, **response}


def job_status(db, row, job_id):
    job = db.get(TryOnJob, str(job_id))
    binding = db.get(JobBinding, str(job_id))
    if (
        not job
        or job.user_id != row.user_id
        or not binding
        or binding.session_id != row.studio_session_id
    ):
        raise AppError(404, "TRY_ON_JOB_NOT_FOUND", "Không tìm thấy job của phiên hội thoại.")
    studio = memory.studio_for(db, row)
    preset = db.get(ModelPreset, studio.model_id)
    stale = (
        binding.model_id != studio.model_id
        or binding.outfit_id != studio.outfit_id
        or studio.active_job_id != job.id
        or binding.model_asset_hash != preset.asset_hash
        or binding.model_asset_version != preset.asset_version
    )
    response = {
        "job_id": job.id,
        "job_status": job.status,
        "stale": stale,
        "generation_complete": False,
        "result_ready": False,
        "review_status": binding.quality_status,
        "conversation": memory.snapshot(db, row),
    }
    if stale:
        return {
            **response,
            "status": "stale",
            "message": "The selection changed. Do not apply or announce this job as the current outfit.",
        }
    if job.status == "SUCCEEDED":
        try:
            result = TryOnResult.model_validate(job.result)
            if (
                {view.view for view in result.views} != {"LEFT", "FRONT", "RIGHT"}
                or not binding.output_hash
                or result.result_image_hash != binding.output_hash
            ):
                raise ValueError("Invalid result identity or views")
            for view in result.views:
                if not view.url.startswith("/media/"):
                    raise ValueError("Invalid result URL")
                path = safe_media_path(view.url.removeprefix("/media/"))
                if (
                    view.view == "FRONT"
                    and hashlib.sha256(path.read_bytes()).hexdigest() != binding.output_hash
                ):
                    raise ValueError("Result image changed")
        except (ValidationError, AppError, OSError, ValueError):
            return {
                **response,
                "status": "invalid_result",
                "message": "The job has no valid result; do not announce success.",
            }
        if str(result.model_id) != binding.model_id or str(result.outfit_id) != binding.outfit_id:
            return {
                **response,
                "status": "invalid_result",
                "message": "Result identity does not match the job binding.",
            }
        return {
            **response,
            "status": "SUCCEEDED",
            "generation_complete": True,
            "result_ready": binding.quality_status == "APPROVED",
            "message": "Generation completed; report the actual review status. Pending or rejected review is not an approved result.",
        }
    return {
        **response,
        "status": job.status,
        "error": {
            "code": str((job.error or {}).get("code", "TRY_ON_FAILED"))[:80],
            "message": str((job.error or {}).get("message", "Try-on failed."))[:300],
        }
        if job.status == "FAILED"
        else None,
    }
