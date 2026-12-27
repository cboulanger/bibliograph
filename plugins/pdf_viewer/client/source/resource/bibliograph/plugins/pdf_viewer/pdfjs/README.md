# PDF.js

Unchanged files of [pdfjs-dist](https://www.npmjs.com/package/pdfjs-dist) 6.5.438, licence Apache 2.0 (`LICENSE`). The files in `cmaps`, `iccs`, `standard_fonts` and `wasm` have licences of their own beside them.

To update, take the same files from a newer package: `legacy/build/pdf.min.mjs`, `legacy/build/pdf.worker.min.mjs`, `LICENSE`, `cmaps/`, `iccs/`, `standard_fonts/`, and from `wasm/` the files `jbig2.wasm`, `openjpeg.wasm` and `qcms_bg.wasm` with their licences. The version "legacy" also runs in browsers that are a few years old. The files that only run scripts in PDF files or work without WebAssembly are left out.
