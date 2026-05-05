"""
Data migration: fill telefono + nacionalidad for all Vimex property owners
using data extracted from MASTER SHEET 2026 - Directorio de propietarios.

Discrepancies noted (not auto-corrected here, see NOTES below):
  - ATH114 (Art Grachoff, id=164) and WH27 (David Kim, id=201) share the
    same email dkim@dndgc.com — possible data-entry error; left as-is.
  - D Anna Lee (id=179, SA209) and DeAnnaLee (id=191, SAN302C) are the same
    person but have separate owner records. Email is identical. The system
    will update both records independently.
  - Co-owners already in DB but not property-linked (Property has single owner FK):
      Georgette Goraieb (id=160) — co-owner of A201
      Joe Serwa          (id=163) — co-owner of ANAH-4A
      Marc Ramsay        (id=188) — co-owner of SAN203F
      Greg Ford          (id=193) — co-owner of SAN304A
      Jorge Martinez     (id=204) — co-owner of ZH42-3
    These records get telefono/nacionalidad updated but are NOT linked to
    properties here — that requires a schema change (ManyToMany or separate
    CoOwner model).
"""
from django.db import migrations

UPDATES = [
    # (owner_id, email_for_verification, telefono, nacionalidad)
    (159, "ngo2000@infinitummail.com",               "921 273 1133",       "NACIONAL"),
    (160, "georgettegng05@hotmail.com",               "921 273 1134",       "EXTRANJERO"),  # co-owner A201
    (161, "tmelesky@gmail.com",                       "817 371-778",        "EXTRANJERO"),
    (162, "dd329@comcast.net",                        "219 718-2129",       "EXTRANJERO"),
    (163, "jas355@comcast.net",                       "",                   "EXTRANJERO"),  # co-owner ANAH-4A
    (164, "dkim@dndgc.com",                           "79162580983",        "EXTRANJERO"),  # Art Grachoff
    (165, "ewamdobosz@gmail.com",                     "984 233 1698",       "EXTRANJERO"),
    (166, "wayne.hing5@gmail.com",                    "1 604 366 5053",     "EXTRANJERO"),
    (167, "b.ziemann@bz-consulting.pl",               "48 660 519 550",     "EXTRANJERO"),
    (168, "bjmeloche5@gmail.com",                     "1 (416) 999-5439",   "EXTRANJERO"),
    (169, "lynnfrances090@gmail.com",                 "847 668 8213",       "EXTRANJERO"),
    (170, "Javier.mariscal78@gmail.com",              "1 262 909-9371",     "NACIONAL"),
    (171, "silvalujanjorge@hotmail.com",              "57 313 676 3057",    "NACIONAL"),
    (172, "freetoday@msn.com",                        "651 442 4603",       "EXTRANJERO"),
    (173, "matt.hamill@me.com",                       "",                   "EXTRANJERO"),
    (174, "easpara@yahoo.com",                        "5869073105",         "EXTRANJERO"),
    (175, "rguzman@regalosypremios.com.mx",           "55 5401 8668",       "NACIONAL"),
    (176, "playapk20@gmail.com",                      "(415) 412 4672",     "EXTRANJERO"),
    (177, "playakaan22@gmail.com",                    "202 559 1369",       "EXTRANJERO"),
    (178, "davidccuriel@icloud.com",                  "6198740203",         "NACIONAL"),
    (179, "deannalee@collectivedestinations.com",     "1 (801) 815-0900",   "EXTRANJERO"),  # D Anna Lee / SA209
    (180, "mike_roberts10@yahoo.com",                 "1 817 371 77 82",    "EXTRANJERO"),
    (181, "luskrenee@yahoo.com",                      "469 261 7234",       "EXTRANJERO"),
    (182, "hardwareken@gmail.com",                    "406 599-5434",       "EXTRANJERO"),
    (183, "domcruz@aol.com",                          "707 978-0070",       "EXTRANJERO"),
    (184, "neil@neilsims.com",                        "415 816-6308",       "EXTRANJERO"),
    (185, "cmbobinchuck@cmbtech.org; mjbobin@mac.com; luanb@mac.com", "330 421-6634", "EXTRANJERO"),
    (186, "mariko.bhakti@gmail.com",                  "1 (646) 714-4316",   "EXTRANJERO"),
    (187, "mjlramsay@gmail.com",                      "604 8166272",        "EXTRANJERO"),  # Julie Ramsay
    (188, "mjlramsay@gmail.com",                      "604 8166272",        "EXTRANJERO"),  # Marc Ramsay (co-owner SAN203F)
    (189, "caseyastaker@gmail.com",                   "415 816-6308",       "EXTRANJERO"),
    (190, "zeimetzken@gmail.com",                     "864477-9857",        "EXTRANJERO"),
    (191, "deannalee@collectivedestinations.com",     "1 801 815 09 00",    "EXTRANJERO"),  # DeAnnaLee / SAN302C
    (192, "laaronford@gmail.com",                     "1 360 510 38 99",    "EXTRANJERO"),
    (193, "123gford@gmail.com",                       "1 360 510 3900",     "EXTRANJERO"),  # co-owner SAN304A
    (194, "rkbronk@outlook.com",                      "1 865 3137772",      "EXTRANJERO"),
    (195, "sjkabir@outlook.com",                      "1 206 276 7601",     "EXTRANJERO"),
    (196, "eddowling@mac.com",                        "1 250 377 1152",     "EXTRANJERO"),
    (197, "kpick4d@hotmail.com",                      "1 702 3553501",      "EXTRANJERO"),
    (198, "davet1320@msn.com",                        "",                   "EXTRANJERO"),
    (199, "markandpeggysue@gmail.com",                "214 534-2747",       "EXTRANJERO"),
    (200, "crystal.flauaus@gmail.com",                "984 127 3466",       "EXTRANJERO"),
    (201, "dkim@dndgc.com",                           "847-759-1349",       "EXTRANJERO"),  # David Kim (WH27)
    (202, "loustorey@hotmail.com",                    "1 403 240 3275",     "EXTRANJERO"),
    (203, "edgaroh8@gmail.com",                       "33 1423 1534",       "NACIONAL"),
    (204, "jhmg12@yahoo.com",                         "510 209 2409",       "NACIONAL"),  # co-owner ZH42-3
    (205, "jonathan.lapointe@seelinc.com",            "1 418 944 8446",     "EXTRANJERO"),
]


def update_contacts(apps, schema_editor):
    Owner = apps.get_model("api", "Owner")
    updated = 0
    skipped = 0
    for owner_id, expected_email, telefono, nacionalidad in UPDATES:
        try:
            owner = Owner.objects.get(pk=owner_id)
        except Owner.DoesNotExist:
            skipped += 1
            continue
        owner.telefono = telefono
        owner.nacionalidad = nacionalidad
        owner.save(update_fields=["telefono", "nacionalidad"])
        updated += 1


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("api", "0019_add_owner_fields"),
    ]

    operations = [
        migrations.RunPython(update_contacts, noop),
    ]
