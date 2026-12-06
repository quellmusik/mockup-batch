# Mockup Batch

Render three still ads per CSV row using Python 3.12 and Pillow. All rendering happens locally. The bundled Inter font is from Google Fonts and includes the SIL Open Font License in `assets/OFL.txt`.

## Quick start

Extract the archive and open a terminal in the folder containing `mockup.py`. With Python 3.12 active, run:

```sh
python -m pip install -r requirements.txt
python mockup.py --image sample/product.png --csv sample/headlines.csv --logo sample/logo.png --out out/
```

The sample includes a transparent speaker illustration, a logo, five headlines, and one blank background color. It produces 15 ads plus `out/contact_sheet.png`. The contact sheet has one row per CSV record and one column per size.

## Use your own inputs

```sh
python mockup.py --image product.png --csv headlines.csv --logo logo.png --out out/
```

Supply a JPG or PNG for the product. Omit `--logo logo.png` to skip the logo. The renderer preserves the complete image and its aspect ratio. Transparent PNGs show the background around the product. Opaque photos retain their original rectangular background.

Save the CSV as UTF-8. Use the headers below. Quote a field containing commas or line breaks. Headline and CTA must contain text.

```csv
headline,cta,bg_color
Take your sound outside,Shop the speaker,#F4DAC5
"Kitchen counter, meet concert hall.",Explore the speaker,
```

Use three or six hex digits, with or without a leading hash. Leave the color blank or omit the column to use a soft gradient sampled from the photo.

## Output and fitting

The first record produces `1_1080x1080.png`, `1_1080x1350.png`, and `1_1080x1920.png`. Numbering starts at 1 and excludes the CSV header. On 9:16, the headline, CTA, and optional logo stay between y=250 and y=1669 inclusive. Headlines have at least 72 px of space on each side. Text wraps at words, splits overwide words, and shrinks to fit. Copy that cannot fit at 12 px produces a row-specific error.

The tool stages the full batch before publishing PNGs. Reusing an output folder replaces matching names and the contact sheet. Choose a fresh folder for a shorter batch if the old folder contains extra numbered ads.
