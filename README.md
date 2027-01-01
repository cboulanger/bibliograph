# Website of Bibliograph

This branch is the website at GitHub Pages: one page (`index.html`) with one stylesheet, without a build step or scripts. The application is in the branch [`main`](https://github.com/cboulanger/bibliograph/tree/main).

- **Address:** https://www.bibliograph.org/, set by the file `CNAME`. GitHub redirects https://bibliograph.org/ and https://cboulanger.github.io/bibliograph/ to it. The DNS records are at IONOS: `www` is a CNAME for `cboulanger.github.io`, and `bibliograph.org` has the A and AAAA records of GitHub Pages.
- **Features:** each plugin of `main`, except `sample`, is a book on the shelf and is named below a feature. If a plugin is added or changes much, update both places, and the list "Not there yet". Say what users get from it, without technical terms.
- **Pictures:** each one in `images/screens` exists in light and in dark (`-dark`), 2000 pixels wide or less, as WebP. They show an example library, never data of real users.
- **Fonts:** the ones of the operating system, in the same order as in the theme of the application, `Font.js` in [qxl.theme-bootlace](https://github.com/cboulanger/qxl.theme-bootlace). Visitors load nothing from other servers.
- **Message:** the page begins with what Bibliograph adds to Zotero: finer access rights, for working together and for publishing bibliographies, and the knowledge graph. Compare only what you have checked in both.
