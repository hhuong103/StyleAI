from uuid import UUID

from sqlalchemy import select

from app.core.errors import AppError
from app.db.models import Color, Occasion, Product, Style, Variant
from app.modules.catalog.repository import ProductRepository, price_of
from app.modules.vell import domain_service as domain
from app.modules.vell.conversation_repository import ConversationRepository
from app.modules.vell.conversation_schemas import ContextAction
from app.modules.vell.domain_models import (
    Composition,
    CompositionItem,
    ConversationMemory,
    ModelPreset,
    StudioSession,
    WardrobeLook,
)
from app.modules.vell.domain_schemas import ComposeInput, GarmentInput

MODEL_SLUGS = {
    "Alex": "alex",
    "Minh": "minh",
    "Marcus": "marcus",
    "Linh": "linh",
    "Amara": "amara",
    "Sofia": "sofia",
    "VELL Utility": "male",
}
HAN_LOOKS = {"denim", "cream", "grey", "lavender", "blue", "formal", "sage", "street"}
GROUPS = {"everyday", "athletic", "sleep", "formal", "party", "street"}


def create(db, user_id, body):
    preset = domain.model(db, body.model_id)
    studio = StudioSession(user_id=user_id, model_id=preset.id)
    db.add(studio)
    db.flush()
    return ConversationRepository(db).add(
        ConversationMemory(
            user_id=user_id,
            studio_session_id=studio.id,
            fashion_preferences={},
            recommended_outfits=[],
            conversation_state={"preserved_slots": [], "pending_edit": None},
        )
    )


def studio_for(db, row, lock=False):
    return domain.owned(db, StudioSession, row.studio_session_id, row.user_id, lock=lock)


def snapshot(db, row):
    studio = studio_for(db, row)
    preset = db.get(ModelPreset, studio.model_id)
    selected = (
        {"id": studio.outfit_id, "source": "catalog"}
        if studio.outfit_id
        else row.selected_reference
    )
    garments = (
        list(
            db.scalars(select(CompositionItem).where(CompositionItem.outfit_id == studio.outfit_id))
        )
        if studio.outfit_id
        else []
    )
    return {
        "session_id": row.id,
        "studio_session_id": studio.id,
        "version": row.version,
        "studio_version": studio.version,
        "selected_model_id": studio.model_id,
        "selected_model_presentation": preset.presentation,
        "fashion_preferences": row.fashion_preferences,
        "recommended_outfit_ids": [ref["id"] for ref in row.recommended_outfits],
        "recommended_outfits": row.recommended_outfits,
        "selected_outfit_id": selected["id"] if selected else None,
        "selected_reference": selected,
        "conversation_state": row.conversation_state,
        "current_try_on_job_id": studio.active_job_id,
        "selected_garments": [
            {
                "slot": item.slot,
                "product_id": item.product_id,
                "variant_id": item.variant_id,
                "color_code": db.get(Product, item.product_id).color_code,
            }
            for item in garments
        ],
        "color_taxonomy": [
            {"code": color.code, "label": color.label}
            for color in db.scalars(
                select(Color).where(Color.active.is_(True)).order_by(Color.code).limit(100)
            )
        ],
        "model_options": [
            {"model_id": model.id, "name": model.name, "presentation": model.presentation}
            for model in db.scalars(select(ModelPreset).order_by(ModelPreset.name).limit(100))
        ],
        "occasion_options": [
            {"code": item.code, "label": item.label}
            for item in db.scalars(
                select(Occasion).where(Occasion.active.is_(True)).order_by(Occasion.code).limit(100)
            )
        ],
        "style_options": [
            {"code": item.code, "label": item.label}
            for item in db.scalars(
                select(Style).where(Style.active.is_(True)).order_by(Style.code).limit(100)
            )
        ],
    }


def check_version(row, version):
    if row.version != version:
        raise AppError(
            409,
            "CONVERSATION_VERSION_CONFLICT",
            "Hội thoại đã thay đổi. Hãy tải lại trạng thái trước khi tiếp tục.",
        )


def reference(db, row, value):
    ref = value.model_dump() if hasattr(value, "model_dump") else value
    if ref["source"] == "catalog":
        try:
            UUID(ref["id"])
        except ValueError as exc:
            raise AppError(422, "INVALID_OUTFIT_REFERENCE", "Cần mã outfit hợp lệ.") from exc
        outfit = domain.owned(db, Composition, ref["id"], row.user_id)
        return {"id": outfit.id, "source": "catalog", "label": outfit.name}
    preset = db.get(ModelPreset, studio_for(db, row).model_id)
    allowed = (
        HAN_LOOKS
        if preset.name == "Han Seo-yeon"
        else {f"{MODEL_SLUGS.get(preset.name)}-{group}" for group in GROUPS}
        if preset.name in MODEL_SLUGS
        else set()
    )
    wardrobe_look = db.get(WardrobeLook, (preset.id, ref["id"]))
    if ref["id"] not in allowed and wardrobe_look is None:
        raise AppError(
            422, "INVALID_OUTFIT_REFERENCE", "Outfit minh họa không thuộc người mẫu hiện tại."
        )
    return {
        "id": ref["id"],
        "source": "illustrative",
        "label": wardrobe_look.label if wardrobe_look else ref["id"],
        "verified_product": False,
    }


def select_reference(db, row, ref, studio):
    current = (
        {"id": studio.outfit_id, "source": "catalog"}
        if studio.outfit_id
        else row.selected_reference
    )
    if not current or (current["id"], current["source"]) != (ref["id"], ref["source"]):
        studio.outfit_id = ref["id"] if ref["source"] == "catalog" else None
        studio.active_job_id = None
        studio.version += 1
        row.conversation_state = {
            **row.conversation_state,
            "preserved_slots": [],
            "pending_edit": None,
        }
    row.selected_reference = ref


def patch(db, row, body):
    check_version(row, body.version)
    studio = studio_for(db, row, lock=True)
    if body.studio_version is not None and body.studio_version != studio.version:
        raise AppError(
            409,
            "STUDIO_VERSION_CONFLICT",
            "Outfit hoặc người mẫu đã thay đổi ở nơi khác. Hãy tải lại trạng thái.",
        )
    if body.model_id is not None and str(body.model_id) != studio.model_id:
        preset = domain.model(db, body.model_id)
        studio.model_id = preset.id
        studio.outfit_id = studio.active_job_id = None
        studio.version += 1
        row.recommended_outfits = []
        row.selected_reference = None
        row.conversation_state = {"preserved_slots": [], "pending_edit": None}
    if body.fashion_preferences is not None:
        row.fashion_preferences = {
            **row.fashion_preferences,
            **body.fashion_preferences.model_dump(exclude_unset=True),
        }
    if body.recommended_outfits is not None:
        refs = [reference(db, row, ref) for ref in body.recommended_outfits]
        if len({(ref["source"], ref["id"]) for ref in refs}) != len(refs):
            raise AppError(422, "DUPLICATE_OUTFIT_REFERENCE", "Danh sách outfit không được trùng.")
        row.recommended_outfits = refs
        row.conversation_state = {
            **row.conversation_state,
            "recommendation_source": body.recommendation_source or "studio",
        }
    if body.selected_reference is not None:
        select_reference(db, row, reference(db, row, body.selected_reference), studio)
    if body.view_category is not None:
        row.conversation_state = {**row.conversation_state, "view_category": body.view_category}
    row.version += 1
    db.flush()
    return snapshot(db, row)


def resolve(db, row, index=None):
    if index is not None:
        if index > len(row.recommended_outfits):
            raise AppError(
                422,
                "OUTFIT_REFERENCE_OUT_OF_RANGE",
                "Số thứ tự không nằm trong danh sách outfit đã lưu.",
            )
        return reference(db, row, row.recommended_outfits[index - 1])
    studio = studio_for(db, row)
    ref = (
        {"id": studio.outfit_id, "source": "catalog"}
        if studio.outfit_id
        else row.selected_reference
    )
    if not ref:
        raise AppError(
            409, "OUTFIT_SELECTION_REQUIRED", "Chưa có outfit hiện tại để xác định món đồ."
        )
    return reference(db, row, ref)


def _finish(db, row, status, **data):
    row.version += 1
    db.flush()
    return {"status": status, **data, "conversation": snapshot(db, row)}


def act(db, row, body: ContextAction):
    check_version(row, body.version)
    studio = studio_for(db, row, lock=True)
    if body.studio_version is not None and body.studio_version != studio.version:
        raise AppError(
            409, "STUDIO_VERSION_CONFLICT", "Studio đã thay đổi. Không áp dụng lệnh vào outfit cũ."
        )
    ref = resolve(db, row, body.outfit_index)
    if body.action == "resolve_reference":
        return {"status": "resolved", "reference": ref, "conversation": snapshot(db, row)}
    if body.action == "select_outfit":
        select_reference(db, row, ref, studio)
        return _finish(db, row, "selected", reference=ref)
    # Never apply edits to an ordinal outfit different from the current selection
    # until the user explicitly selects it; prevents changing another outfit silently.
    current = resolve(db, row)
    if (ref["id"], ref["source"]) != (current["id"], current["source"]):
        raise AppError(
            409,
            "SELECT_REFERENCED_OUTFIT_FIRST",
            "Hãy chọn outfit được nhắc tới trước khi chỉnh sửa.",
        )
    state = dict(row.conversation_state)
    preserved = sorted(
        (set(state.get("preserved_slots", [])) | set(body.keep_slots or []))
        - set(body.release_slots or [])
    )
    if body.slot in preserved:
        raise AppError(
            409,
            "GARMENT_PRESERVED",
            "Món này đang được yêu cầu giữ nguyên. Cần bỏ giữ trước khi đổi.",
        )
    if ref["source"] == "illustrative":
        state["preserved_slots"] = preserved
        if body.action == "edit_garment":
            state["pending_edit"] = {
                "slot": body.slot,
                "color_code": body.color_code,
                "reference": ref,
            }
        row.conversation_state = state
        return _finish(
            db,
            row,
            "catalog_selection_required",
            reference=ref,
            message="The requested slot and preserved garments were remembered. Illustrative images have no verified garment/variant composition; no image or product was changed.",
        )
    outfit = domain.owned(db, Composition, ref["id"], row.user_id)
    items = list(db.scalars(select(CompositionItem).where(CompositionItem.outfit_id == outfit.id)))
    slots = {item.slot for item in items}
    if not set(preserved) <= slots:
        raise AppError(
            422, "GARMENT_SLOT_NOT_PRESENT", "Outfit hiện tại không có món được yêu cầu giữ."
        )
    state["preserved_slots"] = preserved
    state["preserved_garments"] = {
        item.slot: {"product_id": item.product_id, "variant_id": item.variant_id}
        for item in items
        if item.slot in preserved
    }
    if body.action == "keep_garments":
        row.conversation_state = state
        return _finish(db, row, "remembered", reference=ref)
    original = next((item for item in items if item.slot == body.slot), None)
    if not original:
        raise AppError(
            422,
            "GARMENT_SLOT_NOT_PRESENT",
            "Không tìm thấy garment slot. Áo khoác và áo trong phải được xác định rõ.",
        )
    color = db.get(Color, body.color_code)
    if not color or not color.active:
        raise AppError(422, "COLOR_NOT_FOUND", "Màu không có trong taxonomy; không tự đoán mã màu.")
    state["pending_edit"] = {"slot": body.slot, "color_code": body.color_code, "reference": ref}
    product = db.get(Product, original.product_id)
    variant = db.get(Variant, original.variant_id)
    preset = db.get(ModelPreset, studio.model_id)
    gender = "UNISEX" if preset.presentation == "ANDROGYNOUS" else preset.presentation
    pool = list(
        db.scalars(
            select(Product)
            .where(
                Product.active.is_(True),
                *ProductRepository._real_product_conditions(),
                Product.category_code == product.category_code,
                Product.color_code == body.color_code,
                Product.gender.in_([gender, "UNISEX"]),
            )
            .order_by(Product.id)
            .limit(201)
        )
    )
    candidates = []
    budget = (
        row.fashion_preferences.get("budget_max")
        if row.fashion_preferences.get("currency") == "VND"
        else None
    )
    fixed_total = sum(
        price_of(db.get(Product, item.product_id), db.get(Variant, item.variant_id))
        for item in items
        if item.slot != body.slot
    )
    if len(pool) <= 200:
        for candidate in pool:
            if candidate.id in {
                item.product_id for item in items if item.slot != body.slot
            } or not domain.verified_url(db, candidate):
                continue
            for option in candidate.variants:
                if (
                    option.active
                    and option.available
                    and option.size_code == variant.size_code
                    and (budget is None or fixed_total + price_of(candidate, option) <= budget)
                ):
                    candidates.append(
                        {
                            "product_id": candidate.id,
                            "variant_id": option.id,
                            "name": candidate.name,
                            "color_code": candidate.color_code,
                            "size": option.size_code,
                        }
                    )
    chosen = None
    if body.replacement_product_id:
        chosen = next(
            (
                candidate
                for candidate in candidates
                if candidate["product_id"] == str(body.replacement_product_id)
                and candidate["variant_id"] == str(body.replacement_variant_id)
            ),
            None,
        )
        if chosen is None:
            raise AppError(
                409,
                "REPLACEMENT_NOT_ELIGIBLE",
                "Sản phẩm thay thế không còn hợp lệ, sai màu/size hoặc vượt ngân sách VND.",
            )
    elif len(candidates) == 1:
        chosen = candidates[0]
    if chosen is None:
        row.conversation_state = state
        return _finish(
            db,
            row,
            "clarification_required" if candidates or len(pool) > 200 else "no_verified_match",
            reference=ref,
            candidates=candidates[:12],
            candidate_count=len(candidates),
            message="No outfit changed. Ask one clarification or select a returned eligible variant; never invent a replacement.",
        )
    garments = [
        GarmentInput(
            slot=item.slot,
            product_id=chosen["product_id"] if item.slot == body.slot else item.product_id,
            variant_id=chosen["variant_id"] if item.slot == body.slot else item.variant_id,
        )
        for item in items
    ]
    revised = domain.compose(
        db, row.user_id, ComposeInput(name=outfit.name, source_id=outfit.id, garments=garments)
    )
    old_id = ref["id"]
    revised_ref = {"id": revised.id, "source": "catalog", "label": revised.name}
    select_reference(db, row, revised_ref, studio)
    row.recommended_outfits = [
        revised_ref if item["id"] == old_id and item["source"] == "catalog" else item
        for item in row.recommended_outfits
    ]
    state["pending_edit"] = None
    state["last_edit"] = {
        "slot": body.slot,
        "color_code": body.color_code,
        "source_outfit_id": old_id,
        "outfit_id": revised.id,
    }
    row.conversation_state = state
    return _finish(
        db,
        row,
        "outfit_revised",
        outfit=domain.outfit_data(db, revised),
        message="Only the target garment changed; all other product and variant IDs are identical. This is composition metadata, not a generated try-on image.",
    )
