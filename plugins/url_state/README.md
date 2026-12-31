# State in the address

Shows in the address of the page what is open. If you copy the address and send it to somebody, or keep it as a bookmark, it opens the same again. Reloading the page also returns to the same place.

```text
https://library.example.org/#project=7f3a&library=books&folder=K2M4P6QR&item=AB12CD34&page=relations
```

## What the address contains

| Part | Meaning |
| --- | --- |
| `project` | The project in which the library is open |
| `library` | The open library |
| `folder` | The open folder |
| `list` | Another list instead of a folder: the trash, the duplicates, or the items with different copies |
| `search` | The search in the table |
| `item` | The selected item. It is missing if several are selected |
| `page` | The page of the editor, unless it is "Main" |

Other plugins can add parts. The address contains keys, not names, so links still work after something was renamed.

## Opening a link

Whoever opens the link has to log in, if necessary, and then sees what the link is about. A link gives no rights: if you may not see the library, a message says so, and the link stays in the address, so that you can log in with another account. If a folder does not exist any more, the whole library appears instead.

You can also paste a link into a window in which Bibliograph is already open.

## Settings

Administrators choose under "Settings" which parts the address contains. A part without a tick is neither written nor followed in links. Without the library, its folders, items and searches cannot be in the address either.

## What may surprise

- "Back" in the browser leaves Bibliograph, because the address is replaced and not added to the history.
- The address, with the text of a search, stays in the history of the browser. It is not sent to the server.
- If the item is far down in a long list, it appears in the editor, but the table does not scroll to it.
- The address in this tab belongs to the user who is logged in. If somebody else logs in afterwards, it is not followed.
