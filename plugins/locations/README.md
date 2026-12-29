# Locations

Shows where an item is: the folders that contain it, and the same item in other libraries. If the data of these copies have become different, you can bring them up to date.

## What you can do

Select an item, and click "Locations" below the editor. There is a group for each library, with the open library first.

- **See the folders:** each line is a folder that contains the item, with the way to it from the top, such as "Teaching › Winter term › Week 5".
- **Go there** with a click on the line. This also works for folders of other libraries. The item stays selected, and what is open is highlighted.
- **Open the whole library** with a click on its name.

## Which items are the same

Items in other libraries appear if the relation "is the same as" connects them. Copies get it when you copy items to another library, see [Clipboard](../clipboard/README.md), and so do copies in Zotero. The text at the right tells how the two are connected:

| Text | Meaning |
| --- | --- |
| is the same as | The item in the editor has the relation |
| is the same as, linked from there | Only the other item has the relation, for example because it is a copy, and the original could not be changed |
| is the same as, through "…" | An item in the library that is named here connects the two |

## Update copies

Copies are separate items, so a correction in one library does not reach the others. Behind the name of each library, you see how its copy compares with the rest:

| Text | Meaning |
| --- | --- |
| Up to date | All copies have the same values |
| Newest | Nothing is wrong here, but another copy is outdated |
| Outdated: Place, Publisher | Another copy has a newer value, a value that is linked with an authority file, or a value that is missing here |
| Differs: Series | It is not clear which value is right |

"Compare and update …" opens a window with a column for each copy and a line for each field that differs. A value is suggested where possible, and the last column tells why. Click on another value to choose that instead. Nothing changes before you click "Update".

- **"Take all values from here"** chooses everything that this copy has. Its empty fields are left out.
- **"Update this copy"** decides whether a copy changes. You can take values from libraries that you cannot change, but their copies stay as they are.
- **"Leave different"** is for fields that should differ. The page then lists them under "Left different", for all users, until one of the values changes. "Compare again" takes this back.
- **"Undo"** restores the copies, until you select another item. A copy that somebody has changed since then stays as it is.

### Update many items at once

If items of the open library have copies, the sidebar has the entry "Different copies" above the trash, with the number of items whose copies differ. A click shows them in the table, where you can sort and search them, and compare them one by one.

To update many of them, select them and choose "Update copies …" in the menu below the table, or with a right click. This also works for any other selection. A window shows what can be updated:

- **Linked, newer and missing values** are clear cases, which rules 1 to 3 below decide. Text that is newer than a linked name and differs from it does not belong to them, because the link could be wrong. Neither do values that were removed.
- **More complete values** are only updated if you tick them, because the longer value is not always the better one.
- **Everything else** needs your choice. These items stay in the list.

Below, you choose the libraries that may change. While the copies are being updated, you can go on working. Many items cannot be restored in one step, so try it with a few first if you are not sure.

### Which value is suggested

The first rule that fits counts:

1. **Linked with an authority file:** such a name comes before plain text, even if the text is newer. The window tells you if it is. Links to several authority files are combined.
2. **Changed last:** somebody has changed the value in one copy only since the copies last had the same value. If the value was removed there, removing it is suggested.
3. **Missing:** only one value exists, and the other copies have none.
4. **Most complete:** one value contains all others, for example "1972-05" and "1972".

You have to choose if several copies were changed independently, if names are linked with different entries of the same authority file, if the types differ, and in all other cases.

Tags, folders, notes, attachments and relations are never compared, and neither is what describes a single copy, such as the call number or the field "Extra". Fields that a library does not have do not count as different.

## Good to know

- Bibliograph can tell which value is newer only since it has first seen both copies. For copies that were different before, you often have to choose once.
- Copies never update by themselves, because other people may work with them.
- "Different copies" leaves out Zotero libraries that are used without a copy in Bibliograph. The page "Locations" includes them.
- You see only libraries that you can open. If an item in another library connects two copies, they do not appear either.
- Equal titles or identifiers are not enough. Items that only look the same are on the page "Duplicates", see [Duplicates](../duplicates/README.md). If they are the same, add the relation "is the same as" yourself on the page "Relations", see [Relations](../relations/README.md). There you can also remove it.
- If an item is in the trash or was deleted, this is said instead of its folders. Copies in the trash appear only at the item that has the relation.
- Addresses outside of Bibliograph, for example in a Zotero group that is not connected, open in a new tab.
