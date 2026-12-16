# Bank logos

Files in `frontend/img/banks/` were downloaded from each bank's own website on 2026-12-16. They are
the banks' trademarks, used unaltered and only to identify whose card is shown. The About page says
the site is not affiliated with any bank. Remove or replace a logo if its bank asks.

| File | Source |
| --- | --- |
| rajhi.svg | alrajhibank.com.sa, site header |
| snb.svg | alahli.com, site header |
| riyad.svg | riyadbank.com, site header |
| sab.svg | sab.com, site header |
| anb.png | anb.com.sa, site header |
| alinma.svg | alinma.com, site header (light version, shown on their navy #002134) |
| saib.svg | sib.com.sa, theme logo |
| stcbank.png | stcbank.com.sa, touch icon |
| albilad.png | bankalbilad.com.sa, site header |
| aljazira.webp | aljazirabank.com.sa, site header |
| bsf.svg | bsf.sa, site header |
| gib.svg | meem.com.sa, site header |
| d360.png | d360.com, site header |
| vision.svg | visionbank.com.sa, dark version |

A new bank needs a file here and a line in `BANK_LOGOS` in `frontend/js/common.js`. Without one, the
site shows the bank's name only.
