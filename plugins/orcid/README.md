# ORCID

Links names with entries in [ORCID](https://orcid.org), where researchers register themselves and get a number of their own, the ORCID iD. It is good for living persons in research.

It adds ORCID to the services of [Authorities](../authorities/README.md). In the editor, click `…` beside a name, choose `ORCID`, and add the right entry. You can also enter an iD or its address, such as `0000-0002-1825-0097`.

## Connecting your account

Connect your account with your own ORCID iD, and Bibliograph knows which author you are:

1. Choose "Settings" in the menu with your name, and the tab "ORCID". If it is missing, your server is not registered at ORCID, see below.
2. Click on "Connect with ORCID". ORCID opens in a second window. Sign in there, and allow Bibliograph to read your iD.
3. The tab now shows your iD, and your name if it is public in ORCID.

- Bibliograph stores only your iD, this name and the date. It gets no access to your account at ORCID.
- Only administrators, and managers of libraries whose items you have created or changed, can find the connection, with queries in the [knowledge graph](../graph/README.md#who-has-created-and-changed-items). It is never exported.
- You still log in to Bibliograph as before.
- An iD belongs to one account in Bibliograph. To use it for another one, disconnect it first.
- "Disconnect" deletes the connection here. To take back your permission at ORCID too, remove Bibliograph from the trusted organizations in your account there.
- Guests cannot connect an iD.

## Authors who are users

In the [knowledge graph](../graph/README.md#private-data), `foaf:account` leads from the ORCID iD of a person to the account here. It belongs to the private data. This query finds the items that somebody has entered who is also an author:

```sparql
SELECT ?title ?name {
  ?item dcterms:title ?title ; dcterms:creator ?person ; bg:createdBy ?user .
  ?person foaf:account ?user ; foaf:name ?name .
}
```

It finds authors whose names are linked with ORCID, and users who have connected their account.

## Registering the server at ORCID

Administrators do this once. Without it, the tab is missing, and links of names work as usual.

1. Sign in at [ORCID](https://orcid.org/developer-tools) with your own account, and open "Developer tools". Everybody can register there without charge.
2. Enter a name, the address of your Bibliograph and a description, which users see when they sign in. The redirect URI is the address of your Bibliograph with `/orcid/callback` at the end, such as `https://bibliograph.example.org/orcid/callback`. It has to start with `https://`.
3. In Bibliograph, open the settings of this plugin in the plugin manager, and enter the address of Bibliograph and the client ID. Enter the client secret there under "Passwords and keys".

- **ORCID gives each person only one client ID**, and you [must not share it](https://info.orcid.org/public-client-terms-of-service/). You can add the redirect URIs of several servers to yours. Another administrator needs an own one.
- To try it out, register at the [sandbox](https://sandbox.orcid.org) and choose it in the settings. It is a separate ORCID with accounts for tests, and also accepts addresses with `http://`.
- If you remove the registration, users keep their connections and can delete them.

## Good to know

- No key is necessary.
- The results show up to two institutions, so that you can distinguish people with the same name. Somebody who shows no institution in ORCID has none here either.
- Persons in history are not in ORCID. Use [GND](../gnd/README.md) or [Wikidata](../wikidata/README.md) for them.
- ORCID receives a name only when somebody searches for it, and iDs in order to look up their names.
- If you switch the plugin off, links with ORCID stay, but names are no longer looked up there.
- Where ORCID stands among the authority files is a setting of [Authorities](../authorities/README.md).
- ORCID and the iD icon are trademarks of ORCID, Inc.
