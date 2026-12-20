import type { RackProduct } from "@/lib/clothing-rack";

function collection(
  items: [
    id: string,
    name: string,
    color: string,
    description: string,
    variantId: string,
  ][],
  category: string,
): (RackProduct & { shoppingUrl: string })[] {
  return items.map(([id, name, color, description, variantId]) => ({
    id: `hanging-${id}`,
    name,
    color,
    category,
    subcategory: category === "women" ? "WOMENS_JACKETS" : "CLOTHING",
    price: null,
    currency: "VND",
    // The camera loads the matching garment-only PNG by ID.
    frontImage: `/images/try-on/display/${id}.webp`,
    leftImage: null,
    rightImage: null,
    arAsset: null,
    metadata: null,
    availableSizes: [],
    tryOnEnabled: false,
    source: "RETAILER",
    description,
    shoppingUrl: `https://colorfulstandard.com/products/${id}?variant=${variantId}`,
  }));
}

export const clothing = collection(
  [
    [
      "classic-organic-tee-t-shirt-teal-blue-male",
      "Classic Organic Tee - Teal Blue",
      "Teal Blue",
      "The Men's Organic Classic T-Shirt is a wardrobe staple. Style CS1001.",
      "41714949095613",
    ],
    [
      "organic-corduroy-boxy-overshirt-faded-black-male",
      "Organic Corduroy Boxy Overshirt - Faded Black",
      "Faded Black",
      "100% organic cotton corduroy overshirt. Style CS4018.",
      "58547341689157",
    ],
    [
      "merino-wool-v-neck-cardigan-dusty-olive-male",
      "Merino Wool V-Neck Cardigan - Dusty Olive",
      "Dusty Olive",
      "100% recycled merino wool cardigan, made in Portugal. Style CS5092.",
      "59449909281093",
    ],
    [
      "organic-oversized-hood-teal-blue-male",
      "Organic Oversized Hood - Teal Blue",
      "Teal Blue",
      "Introducing our Men's Oversized Organic Hoodie - where comfort meets contemporary style for an effortlessly cool look. Style CS1015.",
      "42051555655869",
    ],
    [
      "organic-flannel-shirt-emerald-green-male",
      "Organic Flannel Shirt - Emerald Green",
      "Emerald Green",
      "A button-front flannel shirt with long sleeves and a pointed collar. Style CS4006.",
      "55269459034437",
    ],
    [
      "organic-workwear-jacket-cedar-brown-1",
      "Organic Workwear Jacket - Cedar Brown",
      "Cedar Brown",
      "A workwear jacket with large patch pockets and a button front. Style CS4008.",
      "47575122608453",
    ],
  ],
  "clothing",
);
export const womensJackets = collection(
  [
    [
      "organic-workwear-jacket-dusty-olive-female",
      "Organic Workwear Jacket - Dusty Olive",
      "Dusty Olive",
      "A utility jacket with front patch pockets and a shirt collar. Style CS4008.",
      "47575160324421",
    ],
    [
      "organic-crop-zip-hood-soft-lavender-female",
      "Organic Crop Zip Hood - Soft Lavender",
      "Soft Lavender",
      "A cropped zip hoodie with a ribbed hem and relaxed sleeves. Style CS2059.",
      "53773596164421",
    ],
    [
      "women-light-organic-tee-women-t-shirt-sapphire-blue-female",
      "Women Light Organic Tee - Sapphire Blue",
      "Sapphire Blue",
      "Introducing our Women's Organic Light T-Shirt. Style CS2051.",
      "48785315823941",
    ],
    [
      "organic-oversized-shirt-red-tangerine-female",
      "Organic Oversized Shirt - Red Tangerine",
      "Red Tangerine",
      "A bright button-down shirt with a relaxed, oversized cut. Style CS4005.",
      "55209501491525",
    ],
    [
      "women-organic-rib-ls-t-shirt-women-ls-t-shirt-cherry-blossom-female",
      "Women Organic Rib LS T-Shirt - Cherry Blossom",
      "Cherry Blossom",
      "A fitted ribbed top with long sleeves and a round neckline. Style CS2055.",
      "53769796714821",
    ],
    [
      "merino-wool-quarter-zip-emerald-green-female",
      "Merino Quarter Zip - Emerald Green",
      "Emerald Green",
      "A fine merino knit with a high collar and a quarter zip. Style CS5091.",
      "55421833544005",
    ],
    [
      "organic-oversized-zip-hood-cherry-blossom-female",
      "Organic Oversized Zip Hood - Cherry Blossom",
      "Cherry Blossom",
      "A roomy pink hoodie with a full-length front zip. Style CS1016.",
      "53773569196357",
    ],
    [
      "women-merino-wool-o-neck-cardigan-red-tangerine-female",
      "Women Merino Wool O-Neck Cardigan - Red Tangerine",
      "Red Tangerine",
      "100% recycled merino wool cardigan, made in Portugal from Italian yarn. Style CS5070.",
      "59447967580485",
    ],
    [
      "organic-oversized-hood-ultra-violet-female",
      "Organic Oversized Hood - Ultra Violet",
      "Ultra Violet",
      "A relaxed pullover hoodie with a front pouch pocket. Style CS1015.",
      "49886968971589",
    ],
    [
      "organic-oversized-crew-emerald-green-female",
      "Organic Oversized Crew - Emerald Green",
      "Emerald Green",
      "A relaxed crewneck sweatshirt with dropped shoulders. Style CS1012.",
      "47057843814725",
    ],
    [
      "women-oversized-organic-t-shirt-women-oversized-t-shirt-scarlet-red-female",
      "Oversized Organic T-Shirt - Scarlet Red",
      "Scarlet Red",
      "A boxy crew-neck tee with wide sleeves. Style CS2056.",
      "53769846915397",
    ],
    [
      "linen-oversized-shirt-soft-yellow-female",
      "Linen Oversized Shirt - Soft Yellow",
      "Soft Yellow",
      "A loose linen shirt with a pointed collar and button cuffs. Style CS4011.",
      "53773601898821",
    ],
    [
      "women-merino-wool-turtleneck-heather-grey-female",
      "Women Merino Wool Turtleneck - Heather Grey",
      "Heather Grey",
      "100% recycled merino wool turtleneck, made in Portugal from Italian yarn. Style CS5071.",
      "59449086968133",
    ],
    [
      "women-merino-wool-collar-cardigan-heather-grey",
      "Women Merino Wool Collar Cardigan - Heather Grey",
      "Heather Grey",
      "100% recycled merino wool cardigan, made in Portugal from Italian yarn. Style CS5080.",
      "55654674858309",
    ],
  ],
  "women",
);

function previewCollection(items: [id: string, name: string, color: string][]) {
  return items.map(([id, name, color]) => ({
    id: `hanging-${id}`,
    name,
    color,
    frontImage: `/images/try-on/hanging/${id}.png`,
    description: "Showroom exclusive. Try this look with your camera.",
    shoppingUrl: null,
  }));
}

export const previewClothing = previewCollection([
  ["navy-puffer", "Summit Down Puffer", "Navy"],
  ["sage-overshirt", "Sage Utility Overshirt", "Sage"],
  ["ivory-knit", "Ivory Cable-knit Cardigan", "Ivory"],
  ["denim-jacket", "Indigo Denim Trucker", "Indigo"],
  ["rust-bomber", "Rust Suede Bomber", "Rust"],
  ["blue-shirt", "Blue Oxford Shirt", "Blue"],
]);

export const previewWomen = previewCollection([
  ["camel-trench", "Camel Belted Trench", "Camel"],
  ["rose-boucle", "Rose Bouclé Jacket", "Dusty rose"],
  ["black-biker", "Black Leather Biker", "Black"],
  ["cream-blazer", "Ivory Tailored Blazer", "Ivory"],
  ["olive-parka", "Olive Cinched Parka", "Olive"],
  ["lilac-puffer", "Lilac Cropped Puffer", "Lilac"],
  ["ivory-wool-coat", "Ivory Wool Coat", "Ivory"],
  ["teal-tweed-jacket", "Teal Tweed Jacket", "Teal"],
  ["burgundy-maxi-dress", "Burgundy Maxi Dress", "Burgundy"],
  ["emerald-long-dress", "Emerald Long Dress", "Emerald"],
  ["mint-tweed-jacket", "Mint Pearl Tweed Jacket", "Mint green"],
  ["butter-yellow-blazer", "Butter Yellow Blazer", "Butter yellow"],
  ["peach-maxi-dress", "Peach Bloom Maxi Dress", "Peach pink"],
  ["sky-blue-maxi-dress", "Sky Blue Maxi Shirt Dress", "Sky blue"],
]);
