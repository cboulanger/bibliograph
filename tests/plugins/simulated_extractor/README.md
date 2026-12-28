# Simulated extraction service

A service for the plugin `reference_extraction` that needs no other system. It finds references in PDFs that were made for tests with `simple_pdf` of `bibliograph.testing`. It is also a complete example of a `ReferenceExtractor`.

References begin with `##` and have the parts family name, year, title, DOI and place, separated by `|`: `##Ehrlich|1913|Grundlegung||3`. The text `WAIT` lets the service work until the user cancels the job.
