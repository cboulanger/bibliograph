# Backup

Saves the content of libraries regularly, and restores it.

## What you can do

Open the menu "Library" in the toolbar and choose "Backups". The window lists the snapshots of this library. You can create one, go back to an older one, or delete one. This needs the role "Manager".

Restoring replaces the whole content of the library, also for all other users. The present content is saved before, so you can go back.

## Settings

| Setting | Default |
| --- | --- |
| Hours between two snapshots. 0 switches the regular snapshots off | 24 |
| Number of regular snapshots to keep for each library | 14 |

Libraries that have not changed get no new snapshot. Snapshots that somebody has made by hand stay until somebody deletes them. Snapshots of deleted libraries stay on the server too, except those of the example libraries of the [guided tour](../demo/README.md).

## Good to know

- **The snapshots are on the same disk as the libraries,** in `plugins/backup` of the data directory. Copy this directory to another place to be safe if the disk fails, or save all data with the [backups of the installation](https://github.com/cboulanger/bibliograph/blob/main/docs/administration/deployment.md#backups).
- **The snapshots do not contain the files of attachments.** A file is kept as long as a snapshot knows its attachment, but if somebody has changed a file, going back does not bring back its old content. Copy the storage for files too, see [References](../references/README.md).
- Users and rights are saved too, in `plugins/backup/app`, but can only be restored by hand: stop the server, replace `app.db` in the data directory by the copy, and delete `app.db-wal` and `app.db-shm`.
- Libraries of other systems, such as [Zotero](../zotero/README.md), are not saved.
