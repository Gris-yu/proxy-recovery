# Language policy

English is the product default, independent of the controller's operating
system language, region, `LANG` or `LC_ALL`. Language is an explicit user choice.

Additional languages are presented in this order: Spanish, then simplified
Chinese. Spanish has its own message catalog and quick start; it is not a
placeholder added only to reorder links. Translations may need community review
for terminology. We do not claim professional linguistic certification.

Default README, operational documentation, public API descriptions and release
notes are English. Translated quick starts live on separate pages. Command names,
configuration keys, machine-readable JSON and error codes are never translated.
Language navigation may use native language names, with Spanish listed before Chinese.

CLI examples:

```text
vpnctl --help
vpnctl --lang es --help
vpnctl --lang zh-CN --help
```

The first command is English even on a Chinese-language system. Unsupported
language catalogs fall back to English. Explicit CLI language choices are
validated. CI checks catalog-key completeness, output contracts, English default
behavior under a non-English locale, and language ordering.
