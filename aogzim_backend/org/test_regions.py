"""
The church's nine regions.

The list has to exist on a fresh install before the first person registers,
and it has to stay the list — the registration form offers exactly what this
endpoint returns, so a stray row from an old import becomes an option somebody
picks and then reports under for ever.
"""

from django.core.management import call_command
from django.urls import reverse

from common.testing import ApiTestCase
from org.management.commands.seed_regions import REGIONS
from org.models import Assembly, Region


class SeedTests(ApiTestCase):
    def seed(self, **options):
        call_command("seed_regions", verbosity=0, **options)

    def test_it_creates_the_nine(self):
        self.seed()
        self.assertEqual(
            set(Region.objects.values_list("name", flat=True)),
            {
                "Bulawayo",
                "Gokwe",
                "Greater Mashonaland",
                "Manicaland North",
                "Manicaland South",
                "Mashonaland West",
                "Masvingo",
                "Matebeleland North",
                "Matebeleland South",
            },
        )
        self.assertEqual(len(REGIONS), 9)

    def test_running_it_twice_changes_nothing(self):
        self.seed()
        before = set(Region.objects.values_list("id", "name"))
        self.seed()
        self.assertEqual(set(Region.objects.values_list("id", "name")), before)

    def test_it_retires_a_region_that_is_not_ours(self):
        """
        Retired, never deleted. Registrations point at these rows and
        assemblies are PROTECTed by them, so a delete would either orphan a
        year of reporting or refuse outright.
        """
        stray = Region.objects.create(name="Midlands")
        Assembly.objects.create(region=stray, name="Gweru Central")

        self.seed()

        stray.refresh_from_db()
        self.assertFalse(stray.is_active)
        self.assertTrue(Region.objects.filter(name="Midlands").exists())
        self.assertTrue(Assembly.objects.filter(name="Gweru Central").exists())

    def test_keep_others_leaves_it_alone(self):
        stray = Region.objects.create(name="Midlands")
        self.seed(keep_others=True)

        stray.refresh_from_db()
        self.assertTrue(stray.is_active)

    def test_a_retired_region_of_ours_is_brought_back(self):
        Region.objects.create(name="Gokwe", is_active=False)
        self.seed()
        self.assertTrue(Region.objects.get(name="Gokwe").is_active)


class ApiTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        call_command("seed_regions", verbosity=0)
        self.url = reverse("org:region-list")

    def test_the_form_is_offered_all_nine_in_alphabetical_order(self):
        names = [row["name"] for row in self.client.get(self.url).data]

        self.assertEqual(len(names), 9)
        self.assertEqual(names, sorted(names), "a dropdown nobody can scan")
        self.assertEqual(names[0], "Bulawayo")
        self.assertEqual(names[-1], "Matebeleland South")

    def test_a_retired_region_is_not_offered(self):
        Region.objects.filter(name="Gokwe").update(is_active=False)
        names = [row["name"] for row in self.client.get(self.url).data]

        self.assertNotIn("Gokwe", names)
        self.assertEqual(len(names), 8)

    def test_it_needs_no_account(self):
        """Members have no account, and this is what their form is built from."""
        self.assertEqual(self.client.get(self.url).status_code, 200)
