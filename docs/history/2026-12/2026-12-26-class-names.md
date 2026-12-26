# Class names from the file path

The client classes no longer write their full name in `@qx.decorator.Class`. The compiler takes it from the path of the file. This follows the [feedback of the qooxdoo developers](https://github.com/cboulanger/bibliograph/issues/333#issuecomment-8046746187) on the proposal for ES6 classes, and needs the new commit of the fork that `client/qooxdoo` points to.

## Decisions

- **All classes use the short form,** so that there is one way to write them. `name` and `namespace` still work, but are only needed for classes inside of functions, which Bibliograph does not have.
- **Unit tests have the name of their file too:** `class Store` in `test/runtime/Store.js`, not `StoreTest`. The compiler requires this if there is no `name`. The tested class is always addressed by its full name, so the two do not collide.
- **A field that hides a property is an error now,** not a warning. qooxdoo checks it in the source version, when an object is created. No class of Bibliograph was affected.
