# Official retailer links for the home runway

The 30 editorial runway pieces now use `src/lib/runway-retailers.ts` for official H&M/UNIQLO product-detail destinations, researched 2026-11-19. `RunwayProductDetail` displays the retailer name in its purchase button, supports Vietnamese/English, and explicitly describes similarity. No Shopee catalog records or database data were modified. Legacy Shopee helper exports remain for compatibility but are no longer used by this detail UI.

Automated checks cover mapping completeness for all 30 pieces, official HTTPS hosts, product-level paths, brand label, new-tab destination and null opener on desktop/mobile. Browser navigation is intercepted in tests, so it does not verify ongoing retailer stock. Stock and shipping remain controlled by the retailer; continuous availability filtering is not implemented in this change.
