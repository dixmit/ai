# Website page arch: structure rules (Odoo 19)

## Skeleton

```xml
<t name="About Us" t-name="website.aboutus">
  <t t-call="website.layout">
    <div id="wrap" class="oe_structure oe_empty">
      <section
        class="s_title pt40 pb40"
        data-snippet="s_title"
        data-name="Title"
      >...</section>
      <!-- more sections -->
    </div>
  </t>
</t>
```

- The page arch (from the website editor "HTML/CSS editor" or `ir.ui.view.arch_db`) is
  **rendered snippet HTML**, not `t-snippet` entries. Sections go directly inside
  `#wrap` or inside `.oe_structure` blocks.
- Keep the existing `t-name`, `name`, `t-call`, `t-set`, `t-if`, `t-ignore` and any
  other directive untouched.
- Keep `#wrap` and every existing `.oe_structure` (they are the editable areas).

## Section anatomy

```
section.s_xxx.pt48.pb48[data-snippet="s_xxx"][data-name="..."]
  .container (or .container-fluid)
    .row
      .col-lg-N (.offset-lg-N)
```

- Root `section` keeps the snippet class (`s_faq_collapse`), `data-snippet`,
  `data-vcss`/`data-vxml` and every `data-*` option the source template has. When the
  template source has no `data-snippet`, add `data-snippet="<template id>"` (the editor
  adds it when dropping the block).
- Spacing: `pt0..pt256`, `pb0..pb256` (multiples of 8/16, e.g. `pt48 pb48`).
- Background / colors: `o_cc o_cc1`..`o_cc5` (color combinations), `bg-black-50`,
  `bg-white-50`, `o_colored_level`, `text-bg-*`; images through
  `oe_img_bg o_bg_img_center` + `style="background-image: url('/web/image/...')"`.
- Columns: Bootstrap 5 grid (`col-lg-4`, `col-md-6`, `offset-lg-1`), `s_nb_column_fixed`
  stops the editor from adding columns.
- Alignment: `text-center`, `text-end`, `align-items-center`,
  `d-flex justify-content-between`, `gap-3`.
- Buttons: `<a href="/contactus" class="btn btn-primary">Text</a>`; secondary
  `btn btn-secondary`; outline `btn btn-outline-primary`.
- Icons: `<i class="fa fa-2x fa-check rounded-circle"/>`.
- Titles: `h1` only once per page; sections use `h2`/`h3` (`display-3-fs`, `h3-fs`,
  `lead` for subtitles).

## Expanding `t-call` inside a snippet

Some source templates delegate to another one (e.g. `s_faq_collapse` calls
`website.s_accordion`). In a page arch the **rendered result** is stored, so open the
called template and inline its markup (resolve `extra_classes.f=...`, `t-set`s, and
`t-att-*`). Replace `t-att-id="..."` with a concrete unique id. Do not leave
`t-call="website.s_*"` in a page.

## Ids and anchors

- Accordion/tabs/carousel children need **unique** ids and matching
  `data-bs-target`/`href`/`aria-controls` (e.g. `myCollapseTab1234567`). Generate new
  unique numbers for every inserted snippet; never reuse the ids of the source.
- Carousels: `id="myCarousel..."` must match the controls'
  `data-bs-target`/`data-bs-slide`.
- Anchors: set `id` on the section and link with `href="#id"`; the editor also adds
  `data-anchor="true"`.

## Images

- Only images shipped with Odoo: `/web/image/website.s_*` (e.g.
  `/web/image/website.s_text_image_default_image`) or `/web/static/img/...`, or the
  paths the source template already uses. Never external URLs.
- Keep `class="img img-fluid"`, `loading="lazy"` and `data-original-id`/`data-mimetype`
  attributes the source has.

## Links and forms

- Internal links: relative (`/contactus`, `/shop`). Mailto/tel as plain `href`.
- `s_website_form`: needs module `website` form support (`website.form_*`); the
  `data-model_name` (e.g. `mail.mail`, `crm.lead` needs `website_crm`) and `action` come
  from the template; do not invent models. Field names must exist on the model; each
  field row copies the `s_website_form_field` structure from the source.

## Text and i18n

- Write plain text in the user's language (translatable by the editor); no
  `t-esc`/`t-out` unless the page already uses QWeb data. Escape `&`, `<` as XML
  (`&amp;`).
- Page arch must stay well-formed XML: self-close empty tags (`<span class="..."/>`),
  quote attributes.

## Editor constraints

- `o_not_editable`, `contenteditable="false"` and `data-oe-*` attributes in a template
  must be copied unchanged.
- Dynamic snippets (`s_dynamic_snippet*`) need `data-filter-id`/`data-template-key` set
  to ids that exist; if unknown ask the user or leave the defaults of the source
  template and say so.
