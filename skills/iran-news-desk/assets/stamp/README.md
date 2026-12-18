# Page stamp (approved 18 Dec 2026)

The only stamp style the page uses. Approved by the page owner; do not change it without asking.

Look:
- Worn rubber stamp: dark blood red (#b8141f / #c8161f) on a semi-transparent dark fill (rgb(8 8 12 / .42)).
- Double red border (outer 5px, thin inner line), rotated about -4deg.
- Font: Anton (condensed). Three lines, each fitted to the full width by `stampfit.js`:
  small top line / rule / BIG WORD / rule / small bottom line.
- Distress: SVG filter `#rough` in `stampfilter.html` (slight edge roughness, chips in letters and border). Letters stay nearly straight; no wobble.
- Size: about 340px wide on an 840x470 photo (about 40% of the width). Never covers a face: it sits on the chest/shoulders, below the chin.

Wording:
- Death sentence: `UPHELD BY THE SUPREME COURT / DEATH SENTENCE / <EVENT · CITY>` (top line only if the Supreme Court upheld it).
- Executed (only when confirmed): `<DATE · CITY> / EXECUTED / MURDERED BY THE TERRORIST REGIME OF THE ISLAMIC REPUBLIC`.
- Regime official: `<NAME · POST> / TERRORIST / OF THE ISLAMIC REPUBLIC REGIME`.
- IRGC commander: `<NAME · POST> / TERRORIST / MEMBER OF IRGC TERRORIST ENTITY`.
- No date on the stamp unless the date of the ruling or execution is known.

Use: link `stamp.css`, put `stampfilter.html` (the SVG) in the page body, load `stampfit.js` and call `document.fonts.ready.then(fitStamps)`.
Markup: `<div class="rs"><div class="ln">TOP</div><div class="hr"></div><div class="ln big">WORD</div><div class="hr"></div><div class="ln">BOTTOM</div></div>`
