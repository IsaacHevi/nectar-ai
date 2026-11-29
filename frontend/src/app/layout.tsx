import type { Metadata } from "next";
import Nav from "@/components/Nav";
import "./globals.css";

export const metadata: Metadata = {
  title: "Nectar AI",
  description: "Private dashboard for paid remote developer gigs found on Hacker News.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-stone-50 text-stone-900 antialiased dark:bg-stone-950 dark:text-stone-100">
        <div className="flex min-h-screen flex-col md:flex-row">
          <aside className="border-b border-stone-200 p-4 dark:border-stone-800 md:w-56 md:border-b-0 md:border-r">
            <p className="mb-4 font-serif text-xl font-semibold">Nectar AI</p>
            <Nav />
          </aside>
          <main className="min-w-0 flex-1 p-6 md:p-10">{children}</main>
        </div>
      </body>
    </html>
  );
}
