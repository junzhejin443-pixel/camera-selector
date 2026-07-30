from datetime import date

from scrapers.brands.basler.adapter import enrich_from_docs

row = {
    "brand": "Basler",
    "model": "acA2440-75um",
    "sku": "107204",
    "series": "ace",
    "sensor": "IMX250",
    "res_w": None,
    "res_h": None,
    "res_text": None,
    "pixel_um": None,
    "optical_format": '2/3"',
    "shutter": None,
    "color": None,
    "mp": 5.0,
    "fps": 75.0,
    "interface": "USB3",
    "lens_mount": None,
    "url": "https://www.baslerweb.com/en/shop/aca2440-75um/",
    "docs_url": None,
    "source": "t",
    "status": "list_only",
    "scraped_at": date.today().isoformat(),
    "remark": None,
}
print(enrich_from_docs(row, sleep_s=0.2))
