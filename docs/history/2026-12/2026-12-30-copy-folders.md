# Copying folders to other libraries

Only items could be copied to another library. Whoever wanted a folder there had to create it and those in it by hand, and copy the items of each. Christian asked for copying folders by dragging and by "Copy" and "Paste", with the folders in them, their items and the attachments.

## What was built

- **Folders can be dropped on other libraries and their folders.** Within a library, this still moves them.
- **"Copy folder" and "Paste"** are in the menu of the folders. The "Paste" below the table does the same.
- **The job of the plugin `clipboard`** takes either items or a folder. It creates the folders and then copies their items, as before.
- **Attachments that belong to no item keep their file.** `add_file()` accepts null as the parent, in our own libraries and in both kinds of libraries in Zotero. Before, the file was lost, also when only the attachment was copied.

## Approaches

- **One job for items and folders (chosen):** everything about conversion, files, relations and restarts exists only once.
- **The client creates the folders and starts a job for each:** it needs almost no change of the server, but stops halfway when the window is closed, and copies an item twice if it is in two folders.
- **A job of its own for folders:** it leaves the job for items alone, but repeats most of it.

## Decisions

- **The server reads the folders when the job runs,** so the client does not have to know them.
- **An item in several of the copied folders is copied once,** and put into all of them. Other folders that it is in are not copied.
- **Folders without items are copied too.** Items in the trash are not.
- **Folders are created level by level,** because Zotero refuses a folder whose parent does not exist yet.
- **If a folder cannot be created, no items are copied,** and the user sees the reason. Otherwise, items would end up in the wrong place. Folders that were created before stay.
- **The keys of the copies follow from the job and the original,** for folders as for items. If the job runs again after a restart, it finds what is there already.
- **Within a library, a folder cannot be pasted.** Its items would be in both folders, which is not what a copy of a folder promises. Moving it is possible by dragging.
- **If the other library stores no files,** each lost file is reported. Libraries in Zotero did not say so before.
- **Notes and attachments that belong to no item are not related to their originals** with `owl:sameAs`, like all other notes and attachments. Zotero refuses such relations to other systems, and with them the whole copy.

## Not included

- Copying the same folder twice creates two copies, as with items. Nothing is merged with a folder of the same name.
- Annotations of PDF files in Zotero, which Bibliograph does not read.
- Copying several folders at once, because the tree lets users select only one.
