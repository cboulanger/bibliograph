# zotero-replica

Keeps a complete local copy of a [Zotero](https://www.zotero.org) library, and synchronizes it in both directions, in the
same way as the Zotero app: changes can be made without a connection, and changes of both sides are combined.

It does not depend on Bibliograph, for which it was written. It uses [Pyzotero](https://pyzotero.readthedocs.io) for the
requests to Zotero's web API, and [fsspec](https://filesystem-spec.readthedocs.io) for WebDAV and S3.

## Use

```python
from pathlib import Path

from zotero_replica import Files, Kind, LibraryId, LocalStorage, Remote, Replica, Synchronizer

replica = Replica(Path("library.db"))
remote = Remote(LibraryId.parse("groups/12345"), api_key)
files = Files(replica, LocalStorage(Path("files")))

# Works without a connection
item = replica.put(Kind.ITEM, {"itemType": "book", "title": "A title"})
replica.put(Kind.ITEM, {**item.data, "title": "Another title"}, expected=item.sequence)

Synchronizer(replica, remote, files).run()
```

- `Replica` is a SQLite file with the JSON objects of the web API, so nothing is lost that Zotero knows. An application asks
  `changes(since)` for what is new.
- `Replica.authorships(keys)` tells who has created and last changed items, as far as Zotero knows it: in groups everybody by
  name, otherwise the owner. What was uploaded from here is not in it, because Zotero only knows the owner of the key. A
  replica from before this was added fetches all items once more.
- `Remote` is a library in Zotero. An application that needs no copy can use it alone.
- `Synchronizer` can be stopped at any time and continues with the next run.
- `Files` keeps the files of attachments in a `Storage`. It downloads all of them, or each when it is opened. `add()` creates
  an attachment, and `replace()` changes the content of a file.

The errors are subclasses of `ReplicaError`. Their messages can be shown to users, and contain no addresses and keys.

`owner_of_key(api_key)` returns the number and the name of its owner, and `profile_address(username)` the address of a user's page at zotero.org. `libraries_of_key(api_key)` returns the owner and all libraries that can be read with it, with the number of items and whether they can be changed.

`OAuth` lets the users of an application create a key at zotero.org without copying it, or confirm who they are:

```python
from zotero_replica import App, KeyRequest, OAuth

oauth = OAuth(App("client key", "client secret"))  # from https://www.zotero.org/oauth/apps
token = oauth.begin("https://example.org/callback")
print(oauth.address(token, KeyRequest("My application", groups="read")))  # open this in the browser of the user
# Zotero then opens the callback address with the parameters oauth_token and oauth_verifier
identity = oauth.finish(token, "the verifier")  # user_id, username and api_key
```

Without a `KeyRequest`, Zotero creates no key. `delete_key(api_key)` deletes one at Zotero.

## Storages for files

They come from the package [zotero-storage](../zotero-storage/README.md): a directory, a WebDAV server in the format of the Zotero
app, or S3. The extras `webdav` and `s3` install what the last two need.

With `Files(shared=True)`, the Zotero apps use the same WebDAV server instead of Zotero's own storage. Zotero allows this only
for the libraries of users, not for those of groups.

## How changes are combined

| Here | In Zotero | Result |
| --- | --- | --- |
| Changed | Not changed | The change is uploaded |
| Changed | Other properties changed | Both changes. Tags, folders and relations are combined one by one |
| Changed | The same property changed differently | A conflict, see below. For folders, Zotero's version stays |
| Changed | Deleted | A conflict. Folders are created again |
| Deleted | Changed | The object comes back |
| File changed | File changed | Both are kept: the one from here becomes a new attachment, with "conflict" in its name |

A conflict (`Replica.conflicts()`) stops only the upload of this item and of the notes and files below it, until `Replica.resolve()` says which version
to keep.

An application that stores something of its own in notes passes `Rules` to `Replica`: which notes count as a part of their
item, so that `changes()` lists the item too, and how two versions of such a note are combined.

An upload states the version that it is based on, for the library and for each object, so nothing in Zotero is overwritten
unseen. If somebody writes at the same time, the synchronization starts again from the new state.

## What is not included

- The index of the full texts, and group metadata
- Uploading saved searches and settings. They are downloaded
- Packing web pages into archives for upload. Archives from Zotero are kept as they are

## Tests

`zotero_replica.testing.FakeZotero` is a Zotero server in memory, which follows the rules of the real one. Applications can use
it for their own tests:

```python
with FakeZotero("groups/7") as zotero:
    remote = Remote(LibraryId("group", 7), zotero.key, endpoint=zotero.endpoint)
```

Writing items and notes, and uploading and changing files, was also tried with a small group on zotero.org, and downloading with public libraries there.
