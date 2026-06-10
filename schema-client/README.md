# ICC XML Schema (bundled)

This directory mirrors **`icc-schema.xsd`** and **`validation/`** from the parent monorepo `xml/` tree so **`conversion-dcp-xml2` can run without sibling `../xml/`**.

- **`icc-schema.xsd`** — main ICC book / XML2 schema.
- **`validation/`** — imported schemas (MathML, `xml.xsd`, etc.). Paths inside `icc-schema.xsd` are relative to this folder (`validation/...`).

When the upstream schema changes, refresh by copying from the monorepo `xml/` directory again.
