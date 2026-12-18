# KICE glyph exception rules - option 2

## Scope

- Han characters remain under their separate exception policy and are excluded from this table.
- The mapping table covers 43 private-use characters observed in the supplied science exam PDF and verified against `HYHWPEQ.TTF` (`HyhwpEQ`).
- Normalize PDF subset names such as `INPILL+HyhwpEQ` to the family `HyhwpEQ` before applying the mapping. Match on **font family + source codepoint**. Never apply these PUA mappings to another font.
- The JSON map is suitable for implementation. The CSV includes glyph IDs, counts, pages, and review notes.

## Preserve as-is

- Keep option markers `①`-`⑤`, Hangul labels `ㄱ`/`ㄴ`/`ㄷ`, circled Hangul such as `㉠`/`㉡`, and labels `(가)`/`(나)`/`(다)` as their original Unicode characters. Do not normalize them into ordinary digits or letters.
- Keep math layout: superscript/subscript, fraction placement, inline spacing, and font run styling. The target character in the mapping describes text meaning; it does not replace source outlines when rendering.
- Keep ordinary Unicode science/math characters on their standard Unicode mappings. Route drawings, graphs, and equation objects through a separate object extraction path.

## Unresolved data

Only the 43 PUA codepoints observed in the reference PDF are mapped. Any unseen PUA value or different font family must remain flagged as `unmapped`, with its original codepoint and glyph ID retained for review. No semantic guess is allowed.

## Verification

The observed PDF subset font was `INPILL+HyhwpEQ`; all 43 observed codepoints exist in the supplied `HYHWPEQ.TTF`, and their rendered outlines match the mapped characters. The minus signs and fraction separator were checked in surrounding equation context.
