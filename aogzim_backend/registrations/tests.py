"""
The Contact / Attendee / Registration separation.

Section 4.2 calls this the single most important modelling decision, and the
test that matters most is `test_one_phone_number_registers_three_children`:
the previous version of this module made `(event, phone)` unique and could not
have passed it.
"""

from common.factories import (
    make_attendee,
    make_contact,
    make_registration,
    priced_event,
)
from common.testing import ApiTestCase
from registrations.models import Attendee, Contact, Registration, possible_duplicates


class ContactTests(ApiTestCase):
    def test_a_phone_number_is_stored_one_way(self):
        """
        The same delegate types 0771234567 one day and +263 77 123 4567 the
        next. Stored verbatim those are two contacts and the status lookup
        finds neither.
        """
        contact = make_contact(phone="0771234567")
        self.assertEqual(contact.phone, "+263771234567")

    def test_the_same_number_in_different_shapes_is_one_contact(self):
        make_contact(phone="0771234567")
        with self.assertRaises(Exception):
            Contact.objects.create(full_name="Someone Else", phone="+263 77 123 4567")

    def test_email_is_lower_cased(self):
        contact = make_contact(email="Jane.Doe@Example.COM")
        self.assertEqual(contact.email, "jane.doe@example.com")


class SeparationTests(ApiTestCase):
    """A phone number must not uniquely identify an attendee."""

    def setUp(self):
        super().setUp()
        self.event, self.categories = priced_event()

    def test_one_phone_number_registers_three_children(self):
        parent = make_contact("Jane Doe", "0771234567")

        people = [
            ("Jane Doe", "Adult"),
            ("John Doe", "Child"),
            ("Mary Doe", "Child"),
        ]
        for name, category in people:
            attendee = make_attendee(parent, name)
            make_registration(self.event, self.categories[category], attendee)

        self.assertEqual(Contact.objects.count(), 1)
        self.assertEqual(Attendee.objects.count(), 3)
        self.assertEqual(Registration.objects.count(), 3)

    def test_the_child_count_counts_attendees_not_numbers(self):
        parent = make_contact("Jane Doe", "0771234567")
        for name in ["John Doe", "Mary Doe", "Peter Doe"]:
            make_registration(
                self.event, self.categories["Child"], make_attendee(parent, name)
            )

        children = Registration.objects.filter(
            event=self.event, category=self.categories["Child"]
        )
        self.assertEqual(children.count(), 3)

    def test_the_total_is_the_sum_of_the_locked_prices(self):
        """The specification's worked example: $20 + $10 + $10 = $40."""
        parent = make_contact("Jane Doe", "0771234567")
        for name, category in [("Jane", "Adult"), ("John", "Child"), ("Mary", "Child")]:
            make_registration(
                self.event, self.categories[category], make_attendee(parent, name)
            )

        total = sum(r.amount for r in Registration.objects.all())
        self.assertEqual(int(total), 40)

    def test_an_attendee_may_have_their_own_number(self):
        parent = make_contact("Jane Doe", "0771234567")
        youth = make_attendee(parent, "John Doe", phone="0772222222")
        self.assertEqual(youth.phone, "+263772222222")
        self.assertNotEqual(youth.phone, parent.phone)


class LookupTests(ApiTestCase):
    """Section 8.6 — one number returns every attendee behind it."""

    def setUp(self):
        super().setUp()
        self.event, self.categories = priced_event()
        self.parent = make_contact("Jane Doe", "0771234567")
        for name in ["John Doe", "Mary Doe", "Peter Doe"]:
            make_registration(
                self.event, self.categories["Child"], make_attendee(self.parent, name)
            )

    def test_the_lookup_returns_all_of_them(self):
        found = Registration.objects.for_phone("0771234567")
        self.assertEqual(found.count(), 3)

    def test_the_lookup_accepts_any_shape_of_the_number(self):
        for shape in ["0771234567", "+263771234567", "263771234567", "+263 77 123 4567"]:
            self.assertEqual(Registration.objects.for_phone(shape).count(), 3, shape)

    def test_an_attendees_own_number_finds_their_registration(self):
        youth = make_attendee(self.parent, "Ruth Doe", phone="0779999999")
        make_registration(self.event, self.categories["Youth"], youth)
        self.assertEqual(Registration.objects.for_phone("0779999999").count(), 1)

    def test_an_unknown_number_finds_nothing_rather_than_everything(self):
        self.assertEqual(Registration.objects.for_phone("0778888888").count(), 0)
        self.assertEqual(Registration.objects.for_phone("").count(), 0)
        self.assertEqual(Registration.objects.for_phone(None).count(), 0)


class DuplicateTests(ApiTestCase):
    """Section 8.4 — warn, do not refuse."""

    def setUp(self):
        super().setUp()
        self.event, self.categories = priced_event()
        self.contact = make_contact("Jane Doe", "0771234567")

    def test_the_same_name_and_number_is_flagged(self):
        make_registration(
            self.event, self.categories["Adult"], make_attendee(self.contact, "John Doe")
        )
        found = possible_duplicates(self.event, "John Doe", "0771234567")
        self.assertEqual(found.count(), 1)

    def test_it_is_a_warning_and_the_second_one_still_saves(self):
        """
        Two cousins called Tendai Moyo behind one phone is a real thing.
        Refusing it sends the organiser looking for a workaround.
        """
        for _ in range(2):
            make_registration(
                self.event,
                self.categories["Adult"],
                make_attendee(self.contact, "Tendai Moyo"),
            )
        self.assertEqual(Registration.objects.count(), 2)

    def test_matching_is_case_insensitive(self):
        make_registration(
            self.event, self.categories["Adult"], make_attendee(self.contact, "John Doe")
        )
        self.assertEqual(possible_duplicates(self.event, "john doe", "0771234567").count(), 1)

    def test_a_different_name_on_the_same_number_is_not_a_duplicate(self):
        make_registration(
            self.event, self.categories["Adult"], make_attendee(self.contact, "John Doe")
        )
        self.assertEqual(possible_duplicates(self.event, "Mary Doe", "0771234567").count(), 0)

    def test_a_cancelled_registration_is_not_a_duplicate(self):
        registration = make_registration(
            self.event, self.categories["Adult"], make_attendee(self.contact, "John Doe")
        )
        registration.cancel()
        self.assertEqual(possible_duplicates(self.event, "John Doe", "0771234567").count(), 0)

    def test_the_same_person_at_a_different_event_is_not_a_duplicate(self):
        other, other_categories = priced_event(code="WS26")
        make_registration(
            self.event, self.categories["Adult"], make_attendee(self.contact, "John Doe")
        )
        self.assertEqual(possible_duplicates(other, "John Doe", "0771234567").count(), 0)


class StatusTests(ApiTestCase):
    """Registration status and payment status are independent (section 9.1)."""

    def setUp(self):
        super().setUp()
        self.event, self.categories = priced_event()
        self.registration = make_registration(
            self.event, self.categories["Adult"], make_attendee(make_contact())
        )

    def test_a_new_paid_event_registration_is_pending_and_unpaid(self):
        self.assertEqual(self.registration.status, Registration.Status.PENDING)
        self.assertEqual(self.registration.payment_status, Registration.PaymentStatus.PENDING)

    def test_a_free_event_registration_needs_no_payment(self):
        free, categories = priced_event(code="FREE26")
        free.payment_required = False
        free.save(update_fields=["payment_required"])
        registration = make_registration(
            free, categories["Adult"], make_attendee(make_contact(phone="0772222222"))
        )
        self.assertEqual(registration.payment_status, Registration.PaymentStatus.NOT_REQUIRED)

    def test_cancelling_a_paid_registration_keeps_the_payment_status(self):
        """
        The state that one combined field could not hold: cancelled, but the
        money was already taken and still has to be reconciled.
        """
        self.registration.payment_status = Registration.PaymentStatus.PAID
        self.registration.save(update_fields=["payment_status"])
        self.registration.cancel("could not travel")

        self.registration.refresh_from_db()
        self.assertEqual(self.registration.status, Registration.Status.CANCELLED)
        self.assertEqual(self.registration.payment_status, Registration.PaymentStatus.PAID)

    def test_confirming_is_idempotent(self):
        self.assertTrue(self.registration.confirm())
        first = self.registration.confirmed_at
        self.assertFalse(self.registration.confirm())
        self.assertEqual(self.registration.confirmed_at, first)


class ReferenceTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.event, self.categories = priced_event()

    def test_the_reference_carries_the_event_code(self):
        registration = make_registration(
            self.event, self.categories["Adult"], make_attendee(make_contact())
        )
        self.assertTrue(registration.reference.startswith("NYC26-"))

    def test_references_avoid_characters_that_are_read_wrong(self):
        """No I, O, 0 or 1 — it gets read down a phone line."""
        for index in range(25):
            registration = make_registration(
                self.event,
                self.categories["Adult"],
                make_attendee(make_contact(phone=f"07712345{index:02d}"), f"Person {index}"),
            )
            suffix = registration.reference.split("-")[1]
            self.assertFalse(set(suffix) & set("IO01"), registration.reference)

    def test_references_are_unique(self):
        references = set()
        for index in range(30):
            registration = make_registration(
                self.event,
                self.categories["Adult"],
                make_attendee(make_contact(phone=f"07733345{index:02d}"), f"Person {index}"),
            )
            references.add(registration.reference)
        self.assertEqual(len(references), 30)


class FieldValueTests(ApiTestCase):
    def test_the_key_and_label_are_copied_onto_the_answer(self):
        """
        So a three-year-old export still says what the answer was to, after
        the question has been renamed or retired.
        """
        from events.models import CustomField
        from registrations.models import RegistrationFieldValue

        event, categories = priced_event()
        field = CustomField.objects.create(event=event, label="T-Shirt Size")
        registration = make_registration(
            event, categories["Adult"], make_attendee(make_contact())
        )

        value = RegistrationFieldValue.objects.create(
            registration=registration,
            field=field,
            field_key=field.key,
            field_label=field.label,
            value="XL",
        )

        field.label = "Shirt size (new supplier)"
        field.save(update_fields=["label"])

        value.refresh_from_db()
        self.assertEqual(value.field_label, "T-Shirt Size")
        self.assertEqual(value.field_key, "t-shirt-size")
