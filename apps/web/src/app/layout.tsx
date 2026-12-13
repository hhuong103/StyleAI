import type { Metadata } from "next";
import { cookies } from "next/headers";
import { LocaleProvider, SkipLink } from "@/components/locale-provider";
import { LOCALE_COOKIE, normalizeLocale } from "@/lib/i18n/locale";
import { Providers } from "@/components/providers";
import { Footer, Navigation } from "@/components/ui";
import { RouteTransition } from "@/components/route-transition";
import "./globals.css";
import "./fonts.css";
import "./runway.css";
import "./apple-design.css";
export const metadata: Metadata = {
  title: {
    default: "STYLE — Your style, thoughtfully put together.",
    template: "%s | STYLE",
  },
  description: "Personal outfit recommendations for your style and occasion.",
};
export default async function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const locale = normalizeLocale((await cookies()).get(LOCALE_COOKIE)?.value);
  return (
    // Browser extensions add attributes to both elements before React hydrates.
    <html lang={locale} suppressHydrationWarning>
      <body suppressHydrationWarning>
        <LocaleProvider initialLocale={locale}>
          <Providers>
            <SkipLink />
            <Navigation />
            <main id="main">
              {process.env.STYLEAI_DEMO === "true" && (
                <aside
                  aria-label="Demo limitations"
                  style={{
                    padding: "12px 20px",
                    background: "#f1f5df",
                    color: "#263014",
                    fontSize: "14px",
                    textAlign: "center",
                  }}
                >
                  {locale === "vi"
                    ? "Bản demo miễn phí · Tắt AI tạo ảnh, thoại và upload ảnh. Lần mở đầu có thể chậm do máy chủ ngủ."
                    : "Free demo · Image AI, voice and image uploads are disabled. The first visit may be slow while the server wakes up."}
                </aside>
              )}
              <RouteTransition>{children}</RouteTransition>
            </main>
            <Footer />
          </Providers>
        </LocaleProvider>
      </body>
    </html>
  );
}
