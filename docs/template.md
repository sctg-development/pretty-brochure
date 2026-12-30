# Template

An ordinary HTML page with its styles. Example: [examples/demo/brochure.html](../examples/demo/brochure.html).

| Written in the page | Becomes |
|---|---|
| `{{name}}` | the text in `values`. It is always a text: HTML in a value is shown, not used |
| `{{picture:scene}}` | the picture, for the `src` of an image |
| `{{parts:model}}` | number of parts of a FreeCAD model, so that a brochure never gives an old number |

Every style, image and `.woff2` font is placed inside the page. Two rules:

- `src="..."` and `href="..."` need their quotes.
- A `url()` in a style is counted **from the folder of the page**, not from the one of the style: everything ends in the page.

## Refused

Scripts, frames, forms, `@import`, `srcset`, and any file from the network or from outside of the folder. A link of the text, `<a href="https://...">`, is allowed.

## Pages

One `<section>` is one page. The size of the paper is written twice, in `@page` of the style and in `output.page`: they must be equal.

Before the PDF, a browser checks the page and stops when an image does not open, or when the text of a section goes over its `<footer>`, or over its bottom
without a footer. The class `bleed` marks an element that may go over the edge, such as a background. The control does not see two texts that cover each other
nor a wrong line break: **look at the PDF**.
