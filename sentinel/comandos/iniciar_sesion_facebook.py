import argparse
import asyncio
from pathlib import Path


from sentinel.configuracion.ajustes import get_settings


async def main() -> None:
    from playwright.async_api import async_playwright

    parser = argparse.ArgumentParser(description="Autenticar sesion de Facebook")
    parser.add_argument(
        "--output",
        default=None,
        help="Ruta de salida (por defecto FB_STATE_PATH). Usa una distinta por cada cuenta del pool.",
    )
    args = parser.parse_args()

    settings = get_settings()
    out_path = Path(args.output) if args.output else Path(settings.fb_state_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    print("Opening Facebook — log in manually, then press Enter in this terminal.")
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(
            viewport={"width": 1280, "height": 900},
            locale="es-MX",
        )
        page = await context.new_page()
        await page.goto("https://www.facebook.com/", wait_until="domcontentloaded")
        input("\n>>> Press Enter after you are logged in and see your feed...\n")
        await context.storage_state(path=str(out_path))
        await browser.close()

    print(f"Session saved to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
