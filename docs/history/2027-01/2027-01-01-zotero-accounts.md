# Zotero accounts

The specification was discussed in a document outside of the repository. This page has the decisions.

## Goal

Users who work with Zotero have an account there. Bibliograph uses it to save them work, and remains the only system with users, passwords and rights:

1. **Registration and keys:** an administrator registers the server at Zotero. From then on, a user gets a key for the own libraries without copying it
2. **Signing in** with Zotero, for users who have an account in Bibliograph
3. **New users** with a Zotero account, if an administrator allows it

## Decisions

- **Everything about Zotero is in the plugin `zotero`.** What other services could need too is a general interface of the core.
- **Zotero offers only OAuth 1.0a.** The requests are signed in `zotero_replica.oauth`, in a few lines, because the usual packages bring much more than the one method that Zotero knows. A test compares the signature with the example in the standard.
- **Each installation is registered on its own.** The address to which Zotero sends users back is part of the registration, so one for all installations is not possible.

## Decided while building registration and keys

- **The browser proves with a cookie of its own that it has started a request.** The cookie of the session is `SameSite=strict`, so it does not arrive when Zotero sends the user back. The other one is `lax`, is sent only to `/zotero/callback`, and is valid for one request and ten minutes. Without it, somebody could make others store a key that is not theirs.
- **Requests are kept in memory.** After a restart, users begin again. A table would have to contain secrets for something that takes a minute.
- **The first window learns through an event that there is an answer,** and then asks for it. It does not watch whether the second window is closed, because browsers cannot tell this reliably after a visit to another site.
- **The trial uses `identity=1`,** so that Zotero creates no key. It stores the registration first, because only the server can sign.
- **The server must be opened at the registered address.** Otherwise the cookie would belong to another one, and the answer would be lost. The server notices this before it sends the user away.
- **If libraries would stop working with a new key, the user is asked,** for example because of another account at Zotero or fewer rights. The new key is tried with each library that uses the key of this user. If the user declines, the new key is deleted at Zotero.
- **A replaced key is deleted at Zotero if it was made for Bibliograph this way.** Only its digest says so, beside the encrypted key. Keys that users have made themselves stay, because they may use them elsewhere. If a user removes or replaces a key in "API keys", or is deleted, it stays at Zotero too: the secret store does not know what a key is.
- **The address of Zotero's web site is a setting,** beside that of the web API, for servers of one's own and for tests.

## Decided while building signing in

- **The core knows only identities.** `ExternalLogin` is the interface for plugins, and the table `connected_accounts` has the ID of the plugin, the number of the account there and its name. Sessions, rights and locked accounts work as before.
- **An account is connected only by somebody who has proved to own both sides:** with a password or a session here, and by signing in at Zotero. The same names or email addresses mean nothing.
- **The user comes back without a session,** because of its strict cookie. If the account is connected, the answer begins a new session. Otherwise a second strict cookie refers to what Zotero has said, for ten minutes, and the login page asks for the password.
- **Administrators need their password.** Otherwise the whole server would depend on an account at Zotero. This is also checked at each login, so it applies to users who become administrators later.
- **The whole page goes to Zotero, without a second window,** because nothing is open before the login. It returns to the same address, so links to items work.
- **One account at Zotero belongs to one account here,** and the other way round.
- **Removing the registration keeps the connections,** so that they work again after a new one.

## Decided while building new users

- **The core creates the account, not the plugin.** It has no `provider`, so that it stays usable when the plugin is switched off. The password is empty until the user or an administrator sets one.
- **Waiting is a state of its own.** Such a user is not active, so that every check of the rights already refuses them, and a second column tells administrators and the login page why. A refused user is locked out, not deleted. Otherwise the same person could ask again at once.
- **The first password ends no sessions** and needs no old one. A session is enough, because there is nothing else to prove.
- **Limits:** 20 new accounts in an hour from one network, and 200 that wait at the same time.
- **The user name can be taken.** The page says so and asks for another one. That this tells whether a user name exists cannot be avoided if people choose their own.
- **User names from LDAP are not reserved,** because the server does not know those who have never logged in. The manual warns about it.

## Not tried with the real Zotero yet

`FakeZotero` has the three steps of OAuth now. They follow [Zotero's documentation](https://www.zotero.org/support/dev/web_api/v3/oauth) and the code of its browser extension. The real server was only asked with an unknown client key, and answered as expected. Open are: what it sends with `identity=1`, whether the callback address has to be exactly the registered one, and whether the page for new keys takes over the rights in its address.
