from helpers import HomeCase

from flat_finder.pipeline import analyze


class PricingTests(HomeCase):
    def test_deposit_not_monthly(self):
        x = analyze(
            'Chełm 37m2 1 pokój', 'wynajem 2200 + kaucja 2000 +czynsz 640 + prąd według zużycia. zmywarka', 2200
        )
        self.assertEqual(x['total'], 2840)
        self.assertEqual(x['deposit'], 2000)
        self.assertEqual(x['status'], 'excluded')
        self.assertFalse(x['exact'])

    def test_unknown_is_not_free(self):
        x = analyze('Jasień 32m2 1 pokój', 'zmywarka', 2100)
        self.assertFalse(x['exact'])
        self.assertEqual(x['total'], 2100)

    def test_negation(self):
        for phrase in ['bez zmywarki', 'brak zmywarki', 'nie ma zmywarki']:
            self.assertFalse(analyze('Siedlce', phrase)['dishwasher'])

    def test_thousands_and_decimals(self):
        self.assertEqual(analyze('', 'czynsz najmu 2 100,50 zł, czynsz administracyjny 450 zł')['total'], 2550.5)

    def test_limits(self):
        self.assertEqual(analyze('Migowo 29m2 2 pokoje', 'zmywarka', 1800)['status'], 'excluded')

    def test_real_world_modifiers(self):
        self.assertEqual(analyze('', 'czynsz administracyjny: ok. 780zl', 2500)['total'], 3280)
        self.assertEqual(analyze('', 'czynsz administracyjny srednio 600', 2400)['total'], 3000)
        self.assertEqual(analyze('', 'oplaty dodatkowe 800 zl', 2500)['total'], 3300)
        self.assertFalse(analyze('', 'Mieszkanie nie jest wyposażone w piekarnik, pralkę ani zmywarkę.')['dishwasher'])

    def test_user_reported_annual_average(self):
        text = (
            'Bardzo dużym atutem są niskie opłaty- zaledwie ok.500zł uśredniając przez cały rok +prąd. Kaucja 3500zł.'
        )
        x = analyze('Jasień 33m2 2 pokoje', text, 2500)
        self.assertEqual(x['admin'], 500)
        self.assertEqual(x['total'], 3000)
        self.assertEqual(x['deposit'], 3500)
        self.assertTrue(x['approximate'])
        self.assertFalse(x['exact'])
        self.assertEqual(x['unknown_utilities'], ['electricity'])
        self.assertEqual(x['status'], 'excluded')

    def test_fee_modifiers_do_not_cross_into_deposit(self):
        self.assertIsNone(analyze('', 'opłaty do ustalenia. Kaucja 3500 zł', 2500)['admin'])
        for text in ['opłaty — jedynie ok. 500 zł', 'opłaty: tylko 500 zł', 'opłaty-zaledwie ok.500zł']:
            self.assertEqual(analyze('', text, 2500)['total'], 3000)

    def test_seasonal_admin_optional_parking(self):
        text = (
            'Opłaty i warunki najmu Opłaty administracyjne: około 660 zł latem i 1 000 zł zimą.'
            'Energia elektryczna: płatna dodatkowo.Kaucja: 3 300 zł.'
            'Opcjonalnie zewnętrzne miejsce postojowe: 200 zł miesięcznie.'
            'Najem długoterminowy, minimum 12 miesięcy, w formule najmu okazjonalnego.'
        )
        x = analyze('Jasień 33m2 2 pokoje', text, 2000)
        self.assertEqual(x['seasonal_admin'], {'summer': 660, 'winter': 1000})
        self.assertEqual(x['seasonal_totals'], {'summer': 2660, 'winter': 3000})
        self.assertEqual(x['total'], 3000)
        self.assertEqual(x['deposit'], 3300)
        self.assertEqual(x['optional_costs'][0]['amount'], 200)
        self.assertEqual(x['unknown_utilities'], ['electricity'])
        self.assertEqual(x['status'], 'excluded')
        self.assertTrue(x['approximate'])
        self.assertIsNone(analyze('', text)['total'])

    def test_season_order_and_clause_boundary(self):
        x = analyze('', 'Czynsz administracyjny: zimą 1000 zł, latem 660 zł. Kaucja 3300 zł', 2000)
        self.assertEqual(x['seasonal_admin'], {'summer': 660, 'winter': 1000})
        self.assertEqual(analyze('', 'Opłaty administracyjne 660 zł. Kaucja 3300 zł zimą', 2000)['seasonal_admin'], {})

    def test_deposit_named_in_months_of_rent(self):
        self.assertEqual(analyze('', 'Dodatkowo kaucja w wysokości jednomiesięcznego czynszu.', 1900)['deposit'], 1900)
        self.assertEqual(analyze('', 'Kaucja dwumiesięczna', 2000)['deposit'], 4000)
        self.assertEqual(analyze('', 'Kaucja 2500 zł, umowa na 12 miesięcy', 2000)['deposit'], 2500)
        self.assertIsNone(analyze('', 'Kaucja do uzgodnienia', 2000)['deposit'])
        self.assertIsNone(analyze('', 'kaucja w wysokości jednomiesięcznego czynszu')['deposit'])

    def test_per_person_flagged(self):
        self.assertTrue(analyze('Migowo 32m2 2 pokoje', 'zmywarka, 900 zł za osobę', 900)['reasons'])


class NoteTests(HomeCase):
    def codes(self, x, field):
        return [n['code'] for n in x[field]]

    def test_notes_are_codes_not_text(self):
        x = analyze(
            'Jasień 33m2 2 pokoje', 'czynsz administracyjny ok. 500 zł + prąd wg zużycia, 900 zł za osobę', 2000
        )
        self.assertEqual(
            self.codes(x, 'warnings'),
            ['ask_people', 'unknown_costs', 'approximate', 'total_unknown', 'per_person_rate'],
        )
        self.assertIn('per_person', self.codes(x, 'reasons'))

    def test_short_term_is_flagged(self):
        self.assertIn(
            'short_term',
            self.codes(analyze('Jasień 33m2 2 pokoje', 'wynajem krótkoterminowy, 200 zł za dobę'), 'reasons'),
        )

    def test_dishwasher_three_states(self):
        self.assertIs(analyze('', 'zmywarka')['dishwasher'], True)
        self.assertIs(analyze('', 'bez zmywarki')['dishwasher'], False)
        self.assertIsNone(analyze('', 'jasna kuchnia')['dishwasher'])
