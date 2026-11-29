---
name: odoo-website-page
description: >-
  Extend an Odoo 19 website page by adding sections built from standard website snippets
  (building blocks) instead of custom HTML. Use when the user pastes the XML/arch/QWeb
  of a website page (t-call="website.layout", #wrap, oe_structure, sections with s_*
  classes) and asks to add, change or restructure content (a FAQ, team, pricing, contact
  form, call to action, features, carousel...), or asks which Odoo snippets/widgets to
  use on a website page. Not for backend form/list views.
---

# Odoo 19 website page: add content with standard snippets

The user pastes the arch of a **website page** and describes what they need. Return the
**complete page XML**, ready to paste back, with the new content built mainly from
Odoo's standard snippets (`s_*`) and their options.

References (read when needed, not all at once):

- `references/snippets.md`: catalog of standard snippets (template id, group, keywords,
  source file).
- `references/page-rules.md`: structure of a page arch, classes, ids, images, forms,
  i18n.

## Workflow

1. **Read the pasted XML.** Identify the root (`t-name`, `t-call="website.layout"`),
   `#wrap`, the `oe_structure` areas, existing sections (`s_*`, `data-snippet`) and
   unique ids already in use. Do not touch what was not asked.
2. **Understand the need.** Ask only if essential data is missing (where to insert,
   texts/language, form target model). Otherwise choose sensible defaults and state
   them. Default insert position: end of `#wrap`, before the last empty `oe_structure`
   if there is one.
3. **Pick snippets.** Search `references/snippets.md` by purpose/keywords. Prefer one
   standard snippet per need; combine several rather than writing custom HTML. Use
   snippets of installed modules only (`website_sale`, `website_blog`,
   `website_event`...) and say which module is required.
4. **Copy the markup from the source, never from memory.**
   `grep -rn 'template id="s_xxx"' /home/cb/doodba19/odoo/custom/src/odoo/addons/*/views`
   (or the path in the catalog). Inline any `t-call` (see page-rules.md), keep root
   classes, `data-snippet`, `data-name`, `data-*` options.
5. **Adapt**: replace texts, links, images (shipped placeholders only), colors
   (`o_cc*`), spacing (`pt*`/`pb*`), number of columns/items by copying the repeated
   item structure. Generate **unique ids** for accordions, tabs, carousels.
6. **Validate** the final XML is well-formed (e.g.
   `python3 -I -c 'from lxml import etree; etree.parse("page.xml")'` on a temp copy in
   the scratchpad; wrap fragments in a root if needed) and that no `id` is duplicated.
7. **Answer** with:
   - one `xml` code block with the full page (all original content preserved, new
     sections included),
   - a short list: section → snippet used → where inserted,
   - notes: required modules, values to review (form model, dynamic filters, texts), any
     custom HTML used and why.

## Rules

- Standard snippet first; custom HTML only when no snippet fits, and flag it explicitly.
- Keep the user's original XML byte-for-byte outside the inserted/changed parts
  (indentation, ids, directives).
- Do not add JS, SCSS, assets or modules; this skill only produces page XML.
- No external image URLs; no invented classes or `data-*` attributes that are not in the
  source snippets.
- Source of truth is the installed Odoo 19 code at
  `/home/cb/doodba19/odoo/custom/src/odoo/addons`; if the catalog and the source differ,
  trust the source.
