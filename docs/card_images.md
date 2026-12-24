# Card pictures

Files in `frontend/img/cards/` come from each bank's own website, fetched on 2026-12-16. They are the
banks' artwork, shown only to identify the card beside its name. The About page says the site is not
affiliated with any bank. If a bank asks, delete the file and the card's `image` line: the page then
draws a plain card.

What was done to them: resized to at most 640 px and saved as webp (Bank Aljazira's are its own SVGs).
`small/` has a 320 px copy of each webp for the wallet and the lists. A new picture needs both.
Some banks only show the card tilted or inside a photo; those were cropped, and these were also
straightened: Albilad Tamkeen Plus (4) and Medad multi-currency, anb almatar, BSF Lifestyle, D360 Ehsan
and Masareef, Vision mada. Nothing was redrawn. In Bank Aljazira's SVGs a plain sans-serif was added as the
fallback for the bank's own font, which visitors do not have.

- Albilad Medad travel, internet and control share one picture: the bank shows the three together and
  does not say which is which.
- meem's three are crops of its banners, so the card's tier is written across the picture. meem Go has no
  picture here: its banner shows a hand that covers part of the card.
- D360 cards come in several colours; one is shown.
- Albilad Medad Digital has no picture on the bank's site.

| File | Source |
| --- | --- |
| albilad_infinite.webp | https://www.bankalbilad.com.sa/ar/personal/cards/credit/Pages/default.aspx |
| albilad_medad_control.webp | https://www.bankalbilad.com.sa/img/personal/Cards/400x400%20Medad%20cards_border.png |
| albilad_medad_internet.webp | https://www.bankalbilad.com.sa/img/personal/Cards/400x400%20Medad%20cards_border.png |
| albilad_medad_multicurrency.webp | https://www.bankalbilad.com.sa/img/Cards/Medad%20Multi%20Currency%20400x400_Ar.png |
| albilad_medad_travel.webp | https://www.bankalbilad.com.sa/img/personal/Cards/400x400%20Medad%20cards_border.png |
| albilad_platinum.webp | https://www.bankalbilad.com.sa/ar/personal/cards/credit/Pages/default.aspx |
| albilad_signature.webp | https://www.bankalbilad.com.sa/ar/personal/cards/credit/Pages/default.aspx |
| albilad_silver.webp | https://www.bankalbilad.com.sa/ar/personal/cards/credit/Pages/default.aspx |
| albilad_tamkeen.webp | https://www.bankalbilad.com.sa/img/Cards/400%20400%20tamkeen-2021.png |
| albilad_tamkeen_plus_classic.webp | https://www.bankalbilad.com.sa/img/Cards/400x400%20Tamkeen%20plus%20%20classc.png |
| albilad_tamkeen_plus_infinite.webp | https://www.bankalbilad.com.sa/img/Cards/400x400%20Tamkeen%20Plus%20inf%20Credit%20Card2022.png |
| albilad_tamkeen_plus_platinum.webp | https://www.bankalbilad.com.sa/img/Cards/400x400%20Tamkeen%20Plus%20Platinum%20Credit%20Card%202022.png |
| albilad_tamkeen_plus_signature.webp | https://www.bankalbilad.com.sa/img/Cards/400x400%20Tamkeen%20Plus%20sig%20Credit%20Card2022.png |
| albilad_travelpass_infinite.webp | https://www.bankalbilad.com.sa/img/personal/Cards/400x400TravelPassinfinite.png |
| albilad_travelpass_signature.webp | https://www.bankalbilad.com.sa/img/personal/Cards/400x400TravelPasssignature.png |
| alinma_charge_classic.webp | https://www.alinma.com/-/media/Project/AlinmaRevamp/Portal/Cards/Digital-cards_Calssic-Charge.png |
| alinma_charge_gold.webp | https://www.alinma.com/-/media/Project/AlinmaRevamp/Portal/Cards/Digital-cards_Gold-Charge.png |
| alinma_charge_infinite.webp | https://www.alinma.com/-/media/Project/AlinmaRevamp/Portal/Cards/Digital-cards_Infinite-Charge.png |
| alinma_charge_platinum.webp | https://www.alinma.com/-/media/Project/AlinmaRevamp/Portal/Cards/Digital-cards_Platinum-Charge.png |
| alinma_charge_signature.webp | https://www.alinma.com/-/media/Project/AlinmaRevamp/Portal/Cards/Digital-cards_Signature-Charge.png |
| alinma_credit_infinite.webp | https://www.alinma.com/-/media/Project/AlinmaRevamp/Portal/Cards/Digital-cards_Infinite-Credit.png |
| alinma_credit_platinum.webp | https://www.alinma.com/-/media/Project/AlinmaRevamp/Portal/Cards/Digital-cards_Platinum-Credit.png |
| alinma_credit_signature.webp | https://www.alinma.com/-/media/Project/AlinmaRevamp/Portal/Cards/Digital-cards_Signature-Credit.png |
| alinma_fursan_infinite.webp | https://www.alinma.com/-/media/Project/AlinmaRevamp/Portal/New-Cards/alfursan-cards-img-01.png |
| alinma_fursan_platinum.webp | https://www.alinma.com/-/media/Project/AlinmaRevamp/Portal/New-Cards/alfursan-cards-img-03.png |
| alinma_fursan_signature.webp | https://www.alinma.com/-/media/Project/AlinmaRevamp/Portal/New-Cards/alfursan-cards-img-02.png |
| alinma_harrods_infinite.webp | https://www.alinma.com/-/media/harrods/card-art-1500.png |
| alinma_purchase_card.webp | https://alinma.com/-/media/Project/AlinmaRevamp/Portal/Cards/Digital-cards_Purches.png |
| alinma_travel_akthr_infinite.webp | https://alinma.com/-/media/ExtraImages/Travel_akthr/TT2.png |
| alinma_travel_akthr_signature.webp | https://alinma.com/-/media/ExtraImages/Travel_akthr/TT3.png |
| alinma_traveler.webp | https://alinma.com/-/media/Project/AlinmaRevamp/Portal/Cards/alinma-traveler-card.png |
| aljazira_ajwaa_digital.svg | https://www.aljazirabank.com.sa/ar-sa/personal/credit-cards |
| aljazira_ajwaa_infinite.svg | https://www.aljazirabank.com.sa/ar-sa/personal/credit-cards |
| aljazira_ajwaa_platinum.svg | https://www.aljazirabank.com.sa/ar-sa/personal/credit-cards |
| aljazira_ajwaa_plus.svg | https://www.aljazirabank.com.sa/ar-sa/personal/credit-cards |
| aljazira_ajwaa_signature.svg | https://www.aljazirabank.com.sa/ar-sa/personal/credit-cards |
| aljazira_mastercard_platinum.svg | https://www.aljazirabank.com.sa/ar-sa/personal/credit-cards |
| aljazira_mastercard_world_elite.svg | https://www.aljazirabank.com.sa/ar-sa/personal/credit-cards |
| aljazira_visa_classic.svg | https://www.aljazirabank.com.sa/ar-sa/personal/credit-cards |
| aljazira_visa_infinite.svg | https://www.aljazirabank.com.sa/ar-sa/personal/credit-cards |
| aljazira_visa_low_limit.svg | https://www.aljazirabank.com.sa/ar-sa/personal/credit-cards |
| aljazira_visa_multi_currency.svg | https://www.aljazirabank.com.sa/ar-sa/personal/credit-cards |
| aljazira_visa_platinum.svg | https://www.aljazirabank.com.sa/ar-sa/personal/credit-cards |
| anb_alfursan_infinite.webp | https://anb.com.sa/o/adaptive-media/image/3669609/Preview-1000x0/all+cards+485x399-02.png |
| anb_alfursan_signature.webp | https://anb.com.sa/o/adaptive-media/image/3669687/Preview-1000x0/all+cards+485x399-01.png |
| anb_almatar_infinite.webp | https://anb.com.sa/web/anb/almatar-infinite-card |
| anb_cashback_digital.webp | https://anb.com.sa/o/adaptive-media/image/3676366/Preview-1000x0/all+cards+485x399-09.png |
| anb_currencies.webp | https://anb.com.sa/o/adaptive-media/image/3676566/Preview-1000x0/all+cards+485x399-08.png |
| anb_mastercard_platinum.webp | https://anb.com.sa/o/adaptive-media/image/3670046/Preview-1000x0/all+cards+485x399-16.png |
| anb_mastercard_titanium.webp | https://anb.com.sa/o/adaptive-media/image/3676201/Preview-1000x0/all+cards+485x399-17.png |
| anb_mastercard_world.webp | https://anb.com.sa/o/adaptive-media/image/3669904/Preview-1000x0/all+cards+485x399-19.png |
| anb_visa_infinite.webp | https://anb.com.sa/o/adaptive-media/image/3669827/Preview-1000x0/all+cards+485x399-05.png |
| anb_visa_low_limit.webp | https://anb.com.sa/o/adaptive-media/image/3676429/Preview-1000x0/all+cards+485x399-06.png |
| anb_visa_platinum.webp | https://anb.com.sa/o/adaptive-media/image/3670111/Preview-1000x0/all+cards+485x399-07.png |
| anb_visa_platinum_low_limit.webp | https://anb.com.sa/o/adaptive-media/image/3676283/Preview-1000x0/all+cards+485x399-15.png |
| anb_visa_signature.webp | https://anb.com.sa/o/adaptive-media/image/3669969/Preview-1000x0/all+cards+485x399-03.png |
| bsf_alfursan_infinite.webp | https://bsf.sa/ContentFiles/10967Image.png |
| bsf_alfursan_platinum.webp | https://bsf.sa/ContentFiles/10965Image.png |
| bsf_almosafer_infinite.webp | https://bsf.sa/ContentFiles/12494Image.png |
| bsf_almosafer_signature.webp | https://bsf.sa/ContentFiles/12631Image.png |
| bsf_lifestyle.webp | https://bsf.sa/ContentFiles/12153Image.png |
| bsf_mastercard_world_elite.webp | https://bsf.sa/ContentFiles/11784Image.png |
| bsf_my_currencies.webp | https://bsf.sa/ContentFiles/11218Image.png |
| bsf_my_space.webp | https://bsf.sa/ContentFiles/11127Image.png |
| bsf_payday.webp | https://bsf.sa/ContentFiles/6042Image.png |
| bsf_visa_infinite_tawafoq.webp | https://bsf.sa/arabic/personal/cards/credit/premium-cards/visa-infinite-tawafoq |
| bsf_visa_platinum_tawafoq.webp | https://bsf.sa/arabic/personal/cards/credit/features-added/visa-platinum-tawafoqa |
| bsf_visa_signature_tawafoq.webp | https://bsf.sa/ContentFiles/11652Image.png |
| d360_debit.webp | https://objectstorage.me-jeddah-1.oraclecloud.com/n/axa3tigaf4dy/b/webcms-uat-bucket/o/debit_card_orange_48aa82f917.png |
| d360_ehsan_prepaid.webp | https://objectstorage.me-jeddah-1.oraclecloud.com/p/vNQNEuoU0CXW5h0lHEVg4RdcUehCrYTazzRD9_d8jTAiT0cu96UPYHjDYoyo3I4m/n/axa3tigaf4dy/b/webcms-uat-bucket/o/image_5_7479957873.png |
| d360_masareef_prepaid.webp | https://objectstorage.me-jeddah-1.oraclecloud.com/p/vNQNEuoU0CXW5h0lHEVg4RdcUehCrYTazzRD9_d8jTAiT0cu96UPYHjDYoyo3I4m/n/axa3tigaf4dy/b/webcms-uat-bucket/o/image_4_33dda2a5f8.png |
| d360_pink.webp | https://objectstorage.me-jeddah-1.oraclecloud.com/n/axa3tigaf4dy/b/webcms-uat-bucket/o/debit_card_pink_c37415bf99.png |
| gib_infinite.webp | https://meem.com.sa/media/fxikayy5/visa-banners-04.png |
| gib_platinum.webp | https://meem.com.sa/media/4renu4yr/visa-banners-06.png |
| gib_signature.webp | https://meem.com.sa/media/zbmnttby/visa-banners-05.png |
| rajhi_cashback_plus_platinum.webp | https://www.alrajhibank.com.sa/Personal/Cards |
| rajhi_cashback_plus_signature.webp | https://www.alrajhibank.com.sa/Personal/Cards |
| rajhi_charge_classic.webp | https://www.alrajhibank.com.sa/-/media/Project/AlRajhi/ARBRevamp/Home/Business/Cards/Cards-for-website.png |
| rajhi_charge_infinite.webp | https://www.alrajhibank.com.sa/Personal/Cards |
| rajhi_charge_platinum.webp | https://www.alrajhibank.com.sa/Personal/Cards |
| rajhi_digital_cashback.webp | https://www.alrajhibank.com.sa/Personal/Cards |
| rajhi_flynas_signature.webp | https://www.alrajhibank.com.sa/Personal/Cards |
| rajhi_fursan_infinite.webp | https://www.alrajhibank.com.sa/Personal/Cards |
| rajhi_fursan_platinum.webp | https://www.alrajhibank.com.sa/Personal/Cards |
| rajhi_gamers.webp | https://www.alrajhibank.com.sa/Personal/Cards |
| rajhi_infinite_credit.webp | https://www.alrajhibank.com.sa/Personal/Cards |
| rajhi_lite.webp | https://www.alrajhibank.com.sa/Personal/Cards |
| rajhi_marriott_bonvoy.webp | https://www.alrajhibank.com.sa/Personal/Cards/Credit-Cards/Marriott-Bonvoy |
| rajhi_platinum_credit.webp | https://www.alrajhibank.com.sa/-/media/Project/AlrajhiPWS/Shared/Home/Personal/Cards/Credit-Cards/Platinum-Credit-Card-2.png |
| rajhi_selective_credit.webp | https://www.alrajhibank.com.sa/Personal/Cards |
| rajhi_signature_credit.webp | https://www.alrajhibank.com.sa/Personal/Cards |
| rajhi_tasawaq.webp | https://www.alrajhibank.com.sa/Personal/Cards |
| rajhi_travel_plus.webp | https://www.alrajhibank.com.sa/Personal/Cards |
| riyad_alfursan_infinite.webp | https://www.riyadbank.com/o/adaptive-media/image/8911789/Preview-1000x0/salaray+transfer-05.png |
| riyad_alfursan_signature.webp | https://www.riyadbank.com/o/adaptive-media/image/8911771/Preview-1000x0/salaray+transfer-04.png |
| riyad_alhilal_platinum.webp | https://www.riyadbank.com/o/adaptive-media/image/7539508/Preview-1000x0/Al+Hilal+Platinum+Cashback.png |
| riyad_alhilal_world_elite.webp | https://www.riyadbank.com/o/adaptive-media/image/7539682/Preview-1000x0/Al+Hilal+World+Elite+Cashback.png |
| riyad_cashback_signature.webp | https://www.riyadbank.com/o/adaptive-media/image/7539436/Preview-1000x0/Visa+Signature+Cashback+Islamic.png |
| riyad_currencies_prepaid.webp | https://www.riyadbank.com/documents/20121/7539313/Currencies+Prepaid+Card.png/05d009de-d8b9-d464-dabe-a3d0a9fa90a8 |
| riyad_dufaat_plus.webp | https://www.riyadbank.com/documents/20121/0/card_small_93-BNPL.png/fa044cab-8fbf-6155-ad2a-47052a1e4212 |
| riyad_level_up.webp | https://www.riyadbank.com/o/adaptive-media/image/9224986/Preview-1000x0/Level+Up.png |
| riyad_mastercard_platinum.webp | https://www.riyadbank.com/o/adaptive-media/image/2448053/Preview-1000x0/MasterCard+Platinum+Credit+Card.svg.png |
| riyad_visa_platinum.webp | https://www.riyadbank.com/o/adaptive-media/image/7539411/Preview-1000x0/Visa+Platinum+Islamic.png |
| riyad_visa_signature.webp | https://www.riyadbank.com/documents/portlet_file_entry/20121/VISA+Signature+Card.png/34593560-ae8d-e99f-eb12-7f4bca6346e0 |
| riyad_visa_virtual_prepaid.webp | https://www.riyadbank.com/o/adaptive-media/image/7539586/Preview-1000x0/Visa+Virtual+Prepaid.png |
| riyad_world_elite_mastercard.webp | https://www.riyadbank.com/o/adaptive-media/image/7539484/Preview-1000x0/Mastercard+World+Elite+Islamic.png |
| riyad_world_mastercard.webp | https://www.riyadbank.com/documents/portlet_file_entry/20121/MC+World+Card.png/0406751f-0dfc-a50c-9657-00386b13eff0 |
| sab_advance.webp | https://www.sab.com/en/personal/compare-credit-cards/ |
| sab_alfursan_black.webp | https://www.sab.com/en/personal/compare-credit-cards/ |
| sab_aqsat.webp | https://www.sab.com/content/dam/sabpws/personal/compare-credit-cards/aqsat-credit-card/sab-aqsat-376X270.png |
| sab_cashback.webp | https://www.sab.com/en/personal/compare-credit-cards/ |
| sab_emirates_infinite.webp | https://www.sab.com/en/personal/compare-credit-cards/ |
| sab_household_salary.webp | https://www.sab.com/content/dam/sabpws/personal/compare-credit-cards/household-salary-card/sab-household-card-376X270.jpg |
| sab_muse_world.webp | https://www.sab.com/en/personal/compare-credit-cards/ |
| sab_my_card.webp | https://www.sab.com/content/dam/sabpws/personal/compare-credit-cards/low-limit-credit-cards/sab-visa--my-card--credit-card/sab-mycard-icon-775x420.png |
| sab_noon.webp | https://www.sab.com/en/personal/compare-credit-cards/ |
| sab_platinum_mc.webp | https://www.sab.com/en/personal/compare-credit-cards/ |
| sab_platinum_visa.webp | https://www.sab.com/en/personal/compare-credit-cards/ |
| sab_premier.webp | https://www.sab.com/en/personal/compare-credit-cards/ |
| sab_qatar_airways.webp | https://www.sab.com/en/personal/compare-credit-cards/ |
| sab_signature.webp | https://www.sab.com/en/personal/compare-credit-cards/ |
| sab_umlaty.webp | https://www.sab.com/content/dam/sabpws/personal/compare-credit-cards/low-limit-credit-cards/sab-umlaty-multi-currency-card-visa/376x270.jpg |
| saib_easypay_household_prepaid.webp | https://www.sib.com.sa/en/personal/cards/prepaid-cards/easypay-household-card |
| saib_easyshopping_prepaid.webp | https://www.sib.com.sa/en/personal/cards/prepaid-cards/easyshopping-card |
| saib_platinum_cashback.webp | https://www.sib.com.sa/ar/personal/cards/credit-cards/platinum-cashback |
| saib_visa_infinite.webp | https://www.sib.com.sa/en/personal/cards/credit-cards/visa-infinite |
| saib_visa_platinum.webp | https://www.sib.com.sa/en/personal/cards/credit-cards/visa-platinum |
| saib_visa_signature.webp | https://www.sib.com.sa/en/personal/cards/credit-cards/visa-signature |
| snb_alfursan_infinite.webp | https://www.alahli.com/-/jssmedia/project/snb/snb-web/03-1-credit-cards-landing-page/resized/visa-infinite-v2.png |
| snb_alfursan_platinum.webp | https://www.alahli.com/-/jssmedia/project/snb/shared/testings/visa-platinum-v2.png |
| snb_cashback.webp | https://www.alahli.com/-/jssmedia/project/snb/snb-web/new-card-images/alahli-cashback-credit-card.png |
| snb_cashback_premium.webp | https://www.alahli.com/-/jssmedia/project/snb/snb-web/03-1-credit-cards-landing-page/resized/2025/new-cashback.png |
| snb_flexi.webp | https://www.alahli.com/-/jssmedia/project/snb/snb-web/flexi-partners/flexi-cc-332x210.png |
| snb_global_multicurrency.webp | https://www.alahli.com/-/jssmedia/project/snb/snb-web/global-multi-currency-credit-card/global-cc-332x210.png |
| snb_platinum.webp | https://www.alahli.com/-/jssmedia/project/snb/snb-web/03-1-credit-cards-landing-page/resized/2025/newplatinum.png |
| snb_prepaid_national_team.webp | https://www.alahli.com/-/jssmedia/project/snb/snb-web/new-card-images/saff-cardprepaid.png |
| snb_prepaid_platinum.webp | https://www.alahli.com/-/jssmedia/project/snb/snb-web/new-card-images/alahli-prepaid-card---platinum.png |
| snb_snbplay_prepaid.webp | https://www.alahli.com/-/jssmedia/project/snb/snb-web/03-6-al-ahli-prepaid-card/resized/snb-without-chip.png |
| snb_titanium.webp | https://www.alahli.com/-/jssmedia/project/snb/snb-web/new-card-images/alahli-credit-card---titanium.png |
| snb_uefa_cashback.webp | https://www.alahli.com/-/jssmedia/project/snb/snb-web/new-card-images/uefa-champions-league-credit-card.png |
| snb_wisam_gold.webp | https://www.alahli.com/-/jssmedia/project/snb/snb-web/new-card-images/alahli-credit-card---world-g.png |
| snb_wisam_platinum.webp | https://www.alahli.com/-/jssmedia/project/snb/snb-web/new-card-images/alahli-credit-card---world-p.png |
| stcbank_infinite_credit.webp | https://stcbank.com.sa/o/adaptive-media/image/137608/Preview-1000x0/STC+Bank+New+Cards.png |
| stcbank_mada_debit.webp | https://stcbank.com.sa/o/adaptive-media/image/104685/Preview-1000x0/mada_card.png |
| stcbank_platinum_credit.webp | https://stcbank.com.sa/o/adaptive-media/image/137594/Preview-1000x0/STC+Bank+New+Cards+%283%29.png |
| stcbank_signature_credit.webp | https://stcbank.com.sa/o/adaptive-media/image/137580/Preview-1000x0/STC+Bank+New+Cards+%281%29.png |
| stcbank_visa_classic_debit.webp | https://stcbank.com.sa/o/stc-digital-physical-cards/assets/card.png |
| stcbank_visa_platinum_debit.webp | https://stcbank.com.sa/o/adaptive-media/image/104365/Preview-1000x0/grey-card+%281%29.png |
| stcbank_visa_signature_debit.webp | https://stcbank.com.sa/o/adaptive-media/image/104509/Preview-1000x0/black-card.png |
| vision_mada.webp | https://assets.visionbank.com.sa/web/uploads/without_friction_image2_79c1aa1519.webp |
