"""
Data migration: fill nacionalidad for Stella property owners using data from
"INFO DE CONTACTO PROPIETARIOS - INFO DE CONTACTO PROP.pdf".

Language (es/en) was already populated for all Stella owners except id=98 and
id=157, which are not present in the source PDF, so those remain empty.

Owners omitted (no nationality listed in PDF):
  id=84  Juan Pablo Pier Rosales
  id=106 Travis Hunt
  id=110 Luis A. Aceves
  id=113 Cintia Papuccio & Pablo Arena
  id=115 Carol Cantinello
  id=123 Karla Zambrano        (note already in DB)
  id=125 José Alfredo Rodriguez Gandarillas  (note already in DB)
  id=128 Mary Negrini Bradley & Michael Nutter
  id=132 Gonzalo Ricaud Rosenzweig
  id=133 María Yolanda Boy
  id=134 Juan del Castillo
  id=136 Marcelo Kazanietz
  id=151 Maria Fernanda O Morla & Brais Revaldería
  id=154 Tyson Cross
  id=158 Claude Rich

Owners not in PDF (not updated):
  id=90  Rogelio Slevan
  id=98  Agathe Viaud
  id=108 Alberto Andrés Rodríguez Villarreal
  id=117 Matthew Eric Johnson
  id=143 Sigurd Hoberg
  id=156 Ana Bañuelos
  id=157 Rod Stiller & Michelle Stiller

Not in DB (property IPANA D410):
  Michael Bhagat — appears in PDF but has no matching Owner record.
"""
from django.db import migrations

UPDATES = [
    # (owner_id, email_for_verification, nacionalidad)
    (80,  "gandradeus@gmail.com",             "MEXICANO || NACIONAL"),
    (81,  "humberto.aguirre.f@gmail.com",     "MEXICANO || NACIONAL"),
    (82,  "daniel.favian@icloud.com",          "MEXICANO || VIVIENDO EN USA"),
    (83,  "alfredo.altamirano.s@gmail.com",    "MEXICANO || NACIONAL"),
    (85,  "marielbautistasanchez@gmail.com",   "MEXICANO || NACIONAL"),
    (86,  "victor.ontiveros1006@gmail.com",    "MEXICANO || NACIONAL"),
    (87,  "thumbkinsmom@yahoo.com",            "EXTRANJERO || VIVE EN PLAYA"),   # PDF: "EXTRANGERO" (typo fixed)
    (88,  "nidd.serrano@gmail.com",            "MEXICANO || VIVIENDO EN ESPAÑA"),
    (89,  "ing.alonso.f@gmail.com",            "MEXICANO || VIVIENDO EN ESPAÑA"),
    (91,  "rmrobert7@gmail.com",               "MEXICANO || NACIONAL"),
    (92,  "rgutierc@hotmail.com",              "MEXICANO || NACIONAL"),
    (93,  "caguilar_99@yahoo.com",             "MEXICANO || NACIONAL"),
    (94,  "abraham.neme@gmail.com",            "MEXICANO || VIVIENDO EN USA"),
    (95,  "bhartley@sasktel.net",              "CANADIENSE"),
    (96,  "geraldgcook@gmail.com",             "AMERICANO"),
    (97,  "ekholov@gmail.com",                 "CANADIENSE"),
    (99,  "kerry@kerrymcavoyphd.com",          "AMERICANO"),
    (100, "joe.donohue1@gmail.com",            "AMERICANO"),
    (101, "thomas.blommers@gmail.com",         "AMERICANO"),
    (102, "info@ericklarson.com",              "AMERICANO"),
    (103, "colin.driscoll86@gmail.com",        "AMERICANO"),
    (104, "captjd82@gmail.com",                "AMERICANO"),
    (105, "fatsmith@yahoo.ca",                 "AMERICANO"),               # PDF: "AMERICANA" (normalised)
    (107, "Showlatinusa@hotmail.com",          "MEXICANO || NACIONAL"),
    (109, "jimkidder@earthlink.net",           "AMERICANO"),
    (111, "nlarson@wmni.net",                  "AMERICANO"),               # PDF: "AMERICANA" (normalised)
    (112, "shirleylarible89@icloud.com",       "AMERICANO"),               # PDF: "AMERICANA" (normalised)
    (114, "lucyruizdelapena@gmail.com",        "MEXICANO || NACIONAL"),
    (116, "gstapleton@gtsii.com",              "AMERICANO || VIVIENDO EN MÉXICO"),
    (118, "raultrevrdz@gmail.com",             "MEXICANO || NACIONAL"),
    (119, "esmeraldamakeup92@gmail.com",       "MEXICANO || VIVIENDO EN USA"),
    (120, "patrick.salvail@gmail.com",         "AMERICANO"),
    (121, "tom8589@att.net",                   "AMERICANO"),
    (122, "eduardo@myangelhost.com",           "CANADIENSE"),
    (124, "djk3326@gmail.com",                 "AMERICANO"),
    (126, "ferrari_viviana@yahoo.com.ar",      "MEXICANO || VIVIENDO EN ESPAÑA"),
    (127, "mathygarcia@gmail.com",             "MEXICANO || VIVIENDO EN USA"),
    (129, "maguilar@cosmosgh.com",             "MEXICANO || NACIONAL"),
    (130, "jcastro1@mac.com",                  "MEXICANO || NACIONAL"),
    (135, "federico.gros@icloud.com",          "MEXICANO || VIVIENDO EN USA"),
    (137, "pruelaspe@gmail.com",               "MEXICANO || NACIONAL"),
    (138, "bepara17@gmail.com",                "MEXICANO || NACIONAL"),
    (139, "dzawatson@hotmail.com",             "AMERICANO"),
    (140, "jmmcusa@gmail.com",                 "GUATEMALA"),
    (141, "roberto@dondisch.com",              "MEXICANO || VIVIENDO EN USA"),
    (142, "sergio@dondisch.com",               "MEXICANO || VIVIENDO EN USA"),
    (144, "eduardo_polob@hotmail.com",         "MEXICANO || NACIONAL"),
    (145, "j.cochoff@verizon.net",             "AMERICANO"),
    (146, "ana.vazquez@prodigy.net.mx",        "MEXICANO || NACIONAL"),
    (147, "moyadevery@gmail.com",              "AMERICANO"),
    (148, "tgraham5752@gmail.com",             "AMERICANO"),
    (149, "reistech@hotmail.com",              "CANADIENSE"),
    (150, "David.Sherwood@colorado.edu",       "AMERICANO"),
    (152, "hbwendler@hotmail.com",             "MEXICANO || VIVIENDO EN ESPAÑA"),
    (153, "gracielarees@hotmail.com",          "CANADIENSE"),
    (155, "jramirezkora@gmail.com",            "MEXICANO || NACIONAL"),
]


def update_stella_contacts(apps, schema_editor):
    Owner = apps.get_model("api", "Owner")

    # No-op on empty/test databases that don't have production owner data
    if not Owner.objects.filter(pk=UPDATES[0][0]).exists():
        return

    errors = []

    for owner_id, email_check, nacionalidad in UPDATES:
        try:
            owner = Owner.objects.get(pk=owner_id)
        except Owner.DoesNotExist:
            errors.append(f"Owner id={owner_id} not found")
            continue

        # Verify email matches to catch data drift
        stored_email = owner.email.lower()
        if email_check.lower() not in stored_email:
            errors.append(
                f"id={owner_id}: email mismatch — "
                f"expected '{email_check}' in '{owner.email}'"
            )
            continue

        owner.nacionalidad = nacionalidad
        owner.save(update_fields=["nacionalidad"])

    if errors:
        raise ValueError("Stella contacts migration errors:\n" + "\n".join(errors))


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("api", "0021_merge_deanna_lee"),
    ]

    operations = [
        migrations.RunPython(update_stella_contacts, noop),
    ]
