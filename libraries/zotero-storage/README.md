# zotero-storage

Keeps the files of attachments in the formats of Zotero. It does not need Zotero, and knows nothing about the application that
uses it.

```python
from pathlib import Path
from zotero_storage import FileInfo, LocalStorage

storage = LocalStorage(Path("files"))
storage.put("ABCD2345", Path("article.pdf"), FileInfo("Smith 2020.pdf", md5="…", mtime=1_700_000_000_000))
storage.fetch("ABCD2345", "Smith 2020.pdf", Path("copy.pdf"))
```

| Class | Place | Format | Extra to install |
| --- | --- | --- | --- |
| `LocalStorage` | A directory | `<key>/<file name>`, as in the directory `storage` of the Zotero app | |
| `WebDavStorage` | A WebDAV server | `<key>.zip` with the file, and `<key>.prop` with its checksum and time, as the Zotero app writes them | `zotero-storage[webdav]` |
| `S3Storage` | Amazon S3, or a service with the same interface | `<prefix>/<key>/<file name>`, without a counterpart in the app | `zotero-storage[s3]` |

- **One file for each attachment.** `put()` replaces an older one, also if it has another name.
- **The key** is that of the attachment in Zotero: 8 digits or capital letters.
- **Names come from other people**, so `safe_name()` removes whatever could lead to another directory.
- **`keys()`** lists the attachments that have a file, for example to find those that nobody needs any more.
- **The errors** are subclasses of `StorageError`. Their messages can be shown to users, and contain no addresses and keys.

## The files `.zotero-*`

The Zotero app keeps notes about an attachment next to its file, only in the local directory and never on WebDAV.
`LocalStorage` leaves them alone when a file is replaced, such as `.zotero-reader-state`. The exception is
`.zotero-ft-cache`, the text of the document, which is deleted because it belongs to the old file.

## Sharing a WebDAV server with the Zotero app

The app always uses the directory `zotero` below its address. It regularly deletes the files there whose keys it does not
know. Use this directory only for attachments that the same library in Zotero has, and another one for everything else.

## Tests

`zotero_storage.testing` starts a WebDAV server and an S3 service for tests.
