import Link from "next/link";

/**
 * Единая точка замены логотипа. Чтобы поменять логотип, положите файл
 * frontend/public/brand/logo.svg (и logo-icon.svg / favicon.svg) и при необходимости
 * поправьте пути здесь. Остальной код менять не нужно.
 */
export default function BrandLogo({ withText = true }: { withText?: boolean }) {
  return (
    <Link href="/" className="brand" aria-label="COREVA AI — на главную">
      <img
        src="/brand/logo-placeholder.svg"
        alt=""
        width={32}
        height={32}
        onError={(e) => {
          (e.currentTarget as HTMLImageElement).style.display = "none";
        }}
      />
      {withText && <span className="brand-text">COREVA AI</span>}
    </Link>
  );
}
