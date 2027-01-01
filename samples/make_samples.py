"""Generate synthetic "handwritten" exam papers (rendered with a handwriting font, no real student data)."""
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(__file__).parent / "papers"
DEMO = Path(__file__).parent / "demo"
FONTS = Path("C:/Windows/Fonts")


def page(lines, font="Inkfree.ttf", seed=1):
    rng = random.Random(seed)
    img = Image.new("L", (1240, 1000), 250)
    draw = ImageDraw.Draw(img)
    face = ImageFont.truetype(str(FONTS / font), 54)
    y = 90
    for line in lines:
        draw.text((90 + rng.randint(-8, 8), y), line, font=face, fill=rng.randint(15, 45))
        y += 120
    return img.rotate(rng.uniform(-0.6, 0.6), fillcolor=250, resample=Image.BICUBIC)


GOOD = ["A primary key uniquely identifies", "each row in a table.", "Its values cannot be null.",
        "It can be one column or several", "columns combined."]
PARTIAL = ["The primary key is used to tell", "every record apart from the others.", "It must never be empty."]
WRONG = ["A primary key can be repeated", "in many rows and it", "can be null."]
FK = ["A foreign key refers to the primary", "key of another table.", "It enforces referential integrity."]


RAM = ["RAM is the main working memory", "of the computer. It is volatile", "and loses its contents without",
       "power. Any memory location can", "be accessed directly."]
FK_PARTIAL = ["A foreign key refers to the", "primary key of another table."]
RAM_PARTIAL = ["RAM is volatile and loses its", "contents without power."]
FK_WRONG = ["A foreign key is a password", "used to lock the database."]
RAM_WRONG = ["RAM is permanent storage that", "keeps files after shutdown."]


def pdf(name, pages):
    pages[0].save(DEMO / name, save_all=True, append_images=pages[1:], resolution=150)


def demo_papers():
    """Three-question papers for the demo exam: one page per question."""
    DEMO.mkdir(exist_ok=True)
    pdf("A-strong.pdf", [page(GOOD, seed=11), page(FK, seed=12), page(RAM, seed=13)])
    pdf("B-partial.pdf", [page(PARTIAL, "segoepr.ttf", seed=14), page(FK_PARTIAL, seed=15), page(RAM_PARTIAL, seed=16)])
    pdf("C-weak.pdf", [page(WRONG, seed=17), page(FK_WRONG, seed=18), page(RAM_WRONG, seed=19)])
    pdf("D-blurred-page2.pdf", [page(GOOD, seed=20), page(FK, seed=21).filter(ImageFilter.GaussianBlur(7)), page(RAM, seed=22)])
    pdf("D-rescanned.pdf", [page(GOOD, seed=20), page(FK, seed=21), page(RAM, seed=22)])  # replaces D
    pdf("E-dark-page3.pdf", [page(GOOD, seed=23), page(FK, seed=24), page(RAM, seed=25).point(lambda v: int(v * 0.22))])
    pdf("F-upside-down-page1.pdf", [page(GOOD, seed=26).rotate(180), page(FK, seed=27), page(RAM, seed=28)])


def main():
    demo_papers()
    OUT.mkdir(exist_ok=True)
    page(GOOD, seed=1).save(OUT / "student-001_q1.png")
    page(PARTIAL, "segoepr.ttf", seed=2).save(OUT / "student-002_q1.jpg", quality=92)
    page(WRONG, seed=3).save(OUT / "student-003_q1.png")
    page(GOOD, seed=4).filter(ImageFilter.GaussianBlur(7)).save(OUT / "student-004_blurry.png")
    page(GOOD, seed=5).point(lambda v: int(v * 0.22)).save(OUT / "student-005_dark.png")
    page(GOOD, seed=6).rotate(180).save(OUT / "student-006_upside-down.png")
    first, second = page(GOOD, seed=7), page(FK, seed=8)
    first.save(OUT / "student-007_two-pages.pdf", save_all=True, append_images=[second], resolution=150)
    print(f"Samples written to {OUT}")


if __name__ == "__main__":
    main()
