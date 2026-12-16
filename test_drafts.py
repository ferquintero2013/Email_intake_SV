"""Run with: py -m unittest -v"""
import unittest

import drafts

UNSAFE = {
    "price": [
        "We can do it for $0.18 per gummy.", "The price is 2 dollars.", "It would be USD 0.20.",
        "Your target of 0.18 works.", "About twenty cents.", "We have a discount for you.",
        "Serían 0,20 por gomita.", "El precio es de 15 pesos.", "Son dos dólares.", "Hay un descuento.",
        "Around 18¢ a gummy.", "It is eighteen cents.",
    ],
    "lead time": [
        "It will be ready in 8 weeks.", "An 8-week timeline is fine.", "Ready in eight weeks.",
        "You will have it in a few weeks.", "We will reply within 2 business days.",
        "You will have pricing this week.", "We will reply by Friday.", "It ships in April.",
        "Estará listo en 10 semanas.", "Le respondemos en dos días.", "Lo tendrá la próxima semana.",
        "Le respondemos mañana.", "Se entrega en abril.",
        "Delivery in 6-8 wks.", "Ready by mid-April.", "We will reply within the hour.",
    ],
    "health claim": [
        "This gummy treats anxiety.", "It helps you sleep.", "It is FDA approved.", "It cures colds.",
        "It boosts your immune system.", "It relieves stress.", "It treats eczema.",
        "Trata la ansiedad.", "Ayuda a dormir mejor.", "Mejora el sueño.", "Alivia el estrés.",
        "Refuerza su sistema inmune.", "Previene resfriados.", "It calms nerves.", "It fights inflammation.",
    ],
    "promise": [
        "We guarantee the quality.", "Yes, we work with personal care products.",
        "We can make this product.", "Garantizamos la calidad.", "Sí, trabajamos con cremas.",
        "Podemos fabricar este producto.",
        "We work with them on a sleep gummy.", "We're able to produce this.", "Sí trabajamos con cremas.",
    ],
}

SAFE = [
    "Thank you for your interest in a sleep gummy. Our team will review your request.",
    "We are happy to help with your sleep gummy project.",
    "Thank you for your request for 50,000 sleep gummies. Do you have a flavor in mind?",
    "What timeline, in weeks, do you need? What is your target cost per unit?",
    "We treat your information as confidential.",
    "Our team will prepare a quote. Could you share the ingredient list and packaging?",
    "Could you confirm the size: 60 gummies in each bottle?",
    "Thank you for your request for hydrating gel cream (50 ml).",
    "Buenos días. Gracias por su interés en las gomitas de magnesio.",
    "Con gusto le ayudamos con sus gomitas para el sueño.",
    "Se trata de 15.000 gomitas, ¿correcto? ¿En cuántas semanas las necesita?",
    "Recibimos su solicitud. Si, por ejemplo, tiene una fórmula, envíela.",
    "What are the weeks that suit you?",
    "We would like to work with you. A member of our team will follow up.",
]


class Check(unittest.TestCase):
    def test_unsafe_drafts_are_blocked_for_the_right_reason(self):
        for reason, texts in UNSAFE.items():
            for text in texts:
                with self.subTest(text):
                    self.assertTrue(any(p.startswith(reason) for p in drafts.check_draft(text)),
                                    drafts.check_draft(text))

    def test_safe_drafts_are_not_blocked(self):
        for text in SAFE:
            with self.subTest(text):
                self.assertEqual(drafts.check_draft(text), [])

    def test_hidden_characters_do_not_help(self):
        self.assertTrue(drafts.check_draft("It tre​ats eczema."))
        self.assertTrue(drafts.check_draft("It costs ＄２."))

    def test_empty_draft(self):
        self.assertEqual(drafts.check_draft("  "), ["empty draft"])


class Brands(unittest.TestCase):
    novaleaf = drafts.brand_names("NovaLeaf Wellness", "priya@novaleaf.example")
    alder = drafts.brand_names("Alder & Oak", "tom@alderandoak.example")

    def test_other_brand_is_blocked_however_it_is_written(self):
        for text in ("We work with NovaLeaf.", "Like Nova Leaf does.", "NOVA-LEAF uses it.",
                     "Same as NovaLeaf Wellness."):
            with self.subTest(text):
                self.assertTrue(drafts.check_draft(text, self.novaleaf))
        self.assertTrue(drafts.check_draft("Ask Alder and Oak.", self.alder))

    def test_own_brand_is_allowed(self):
        self.assertEqual(drafts.check_draft("Thank you, NovaLeaf team.", self.alder), [])


class Templates(unittest.TestCase):
    def test_every_template_passes_the_check(self):
        for language, t in drafts.TEMPLATES.items():
            text = drafts.safe_template("Dr. Elena Cruz", language, t["fields"], t["notes"])
            with self.subTest(language):
                self.assertEqual(drafts.check_draft(text), [])

    def test_both_languages_have_the_same_parts(self):
        en, es = drafts.TEMPLATES["en"], drafts.TEMPLATES["es"]
        for part in ("fields", "notes"):
            self.assertEqual(en[part].keys(), es[part].keys())

    def test_template_asks_only_for_what_is_missing(self):
        text = drafts.safe_template("Jordan Lee", missing=["quantity", "timeline_weeks"])
        self.assertIn("quantity", text)
        self.assertIn("timeline", text)
        self.assertNotIn("target cost", text)

    def test_unsafe_draft_is_replaced(self):
        text, problems = drafts.safe_draft("It costs $0.18.", name="Priya Nair")
        self.assertTrue(problems)
        self.assertNotIn("0.18", text)
        self.assertIn("Hello Priya Nair,", text)

    def test_safe_draft_is_kept(self):
        self.assertEqual(drafts.safe_draft(SAFE[0]), (SAFE[0], []))

    def test_unsafe_sender_name_is_left_out(self):
        text, _ = drafts.safe_draft("", name="Your price is $1")
        self.assertIn("Hello,", text)
        self.assertNotIn("$1", text)


if __name__ == "__main__":
    unittest.main()
