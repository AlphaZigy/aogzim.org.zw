"""
The storeroom, equipment and meals.

What must hold: stock is what the movements say, nothing is issued that is
not on the shelf, donated goods go in once, mistakes are voided not erased,
and only the events team changes anything.
"""

import datetime
import uuid
from io import StringIO

from django.core.management import call_command
from django.urls import reverse

from accounts.access import forget
from accounts.models import AccessToken, Role, User, UserRole
from audit.models import AuditLog
from common.factories import priced_event
from common.testing import ApiTestCase
from events.models import EventUserAssignment
from finance.services import record_donation

from .models import Equipment, Meal, StockMovement, StoreItem

DAY = datetime.date(2026, 12, 26)


class LogisticsCase(ApiTestCase):
    def setUp(self):
        super().setUp()
        call_command("seed_rbac", stdout=StringIO())
        self.event, _ = priced_event(code="NYC26", name="NYC 2026")
        self.other_event, _ = priced_event(code="WS26", name="Winter School")
        # Logistics is the events team's work: a system role, every event.
        self.logistics = self.events_team("store@example.com")
        # Sees the store (to plan spending against it) but changes nothing.
        self.viewer = self.staff("viewer@example.com", "event-treasurer")
        self.gate = self.staff("gate@example.com", "gate")
        self.as_(self.logistics)

    def staff(self, email, role, event=None):
        user = User.objects.create_user(email=email, password="pw", full_name=email.split("@")[0].title())
        EventUserAssignment.objects.create(event=event or self.event, user=user, role=Role.objects.get(slug=role))
        forget(user)
        return user

    def events_team(self, email):
        user = User.objects.create_user(email=email, password="pw", full_name=email.split("@")[0].title())
        UserRole.objects.create(user=user, role=Role.objects.get(slug="events-team"))
        forget(user)
        return user

    def as_(self, user):
        _token, plain = AccessToken.objects.issue(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {plain}")

    def url(self, name, event=None, **kwargs):
        return reverse(f"events:{name}", kwargs={"event_id": (event or self.event).pk, **kwargs})

    def item(self, name="Rice", unit="kg", **extra):
        response = self.client.post(self.url("store"), {"name": name, "unit": unit, **extra}, format="json")
        return response.data["id"]

    def move(self, item_id, kind, quantity, **extra):
        return self.client.post(
            self.url("store-movements", pk=item_id),
            {"kind": kind, "quantity": quantity, **extra},
            format="json",
        )


class AccessTests(LogisticsCase):
    def test_the_gate_cannot_see_the_store(self):
        self.as_(self.gate)
        self.assertEqual(self.client.get(self.url("store")).status_code, 403)

    def test_the_treasurer_sees_but_cannot_change(self):
        self.as_(self.viewer)
        self.assertEqual(self.client.get(self.url("store")).status_code, 200)
        response = self.client.post(self.url("store"), {"name": "Rice", "unit": "kg"}, format="json")
        self.assertEqual(response.status_code, 403)

    def test_an_organiser_does_not_see_the_store(self):
        self.as_(self.staff("org@example.com", "event-administrator"))
        self.assertEqual(self.client.get(self.url("store")).status_code, 403)

    def test_another_event_is_out_of_reach(self):
        self.as_(self.viewer)
        self.assertEqual(self.client.get(self.url("store", event=self.other_event)).status_code, 403)

    def test_the_events_team_reaches_every_event(self):
        self.assertEqual(self.client.get(self.url("store", event=self.other_event)).status_code, 200)


class StoreTests(LogisticsCase):
    def test_the_same_item_typed_twice_is_one_item(self):
        first = self.item("Rice", "kg")
        self.assertEqual(self.item("rice ", "KG"), first)
        self.assertEqual(StoreItem.objects.count(), 1)

    def test_stock_is_received_less_issued(self):
        rice = self.item()
        self.move(rice, "received", "100", party="OK Supermarket")
        response = self.move(rice, "issued", "30", party="Kitchen")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["item"]["on_hand"], "70")

    def test_nothing_is_issued_that_is_not_there(self):
        rice = self.item()
        self.move(rice, "received", "10")
        response = self.move(rice, "issued", "10.5")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "short")

    def test_a_write_off_needs_a_reason(self):
        rice = self.item()
        self.move(rice, "received", "10")
        self.assertEqual(self.move(rice, "written_off", "2").data["code"], "reason")
        self.assertEqual(self.move(rice, "written_off", "2", note="Weevils").status_code, 201)

    def test_a_retried_movement_counts_once(self):
        rice = self.item()
        client_id = str(uuid.uuid4())
        self.move(rice, "received", "10", client_id=client_id)
        self.assertEqual(self.move(rice, "received", "10", client_id=client_id).status_code, 200)
        self.assertEqual(StockMovement.objects.count(), 1)

    def test_voiding_a_delivery_already_used_is_refused(self):
        rice = self.item()
        delivery = self.move(rice, "received", "10").data["movement"]["id"]
        self.move(rice, "issued", "8")
        response = self.client.post(self.url("movement-void", pk=delivery), {"reason": "Wrong"}, format="json")
        self.assertEqual(response.data["code"], "issued")

    def test_a_voided_issue_goes_back_on_the_shelf(self):
        rice = self.item()
        self.move(rice, "received", "10")
        issue = self.move(rice, "issued", "4").data["movement"]["id"]
        self.client.post(self.url("movement-void", pk=issue), {"reason": "Not taken"}, format="json")
        stock = {row["id"]: row["on_hand"] for row in self.client.get(self.url("store")).data}
        self.assertEqual(stock[rice], "10")

    def test_low_stock_is_flagged(self):
        rice = self.item(reorder_level="20")
        self.move(rice, "received", "25")
        self.move(rice, "issued", "6")
        row = next(r for r in self.client.get(self.url("store")).data if r["id"] == rice)
        self.assertTrue(row["low"])

    def test_the_unit_cannot_change_once_stock_has_moved(self):
        rice = self.item()
        self.move(rice, "received", "10")
        response = self.client.patch(self.url("store-item", pk=rice), {"unit": "bags"}, format="json")
        self.assertEqual(response.data["code"], "unit")


class DonatedGoodsTests(LogisticsCase):
    def setUp(self):
        super().setUp()
        self.gift, _ = record_donation(
            event=self.event, user=self.logistics, kind="goods",
            donor_name="Mrs Dube", description="20 × 10 kg rice",
        )

    def test_donated_goods_wait_until_received(self):
        waiting = self.client.get(self.url("donated-goods")).data
        self.assertEqual([d["receipt_no"] for d in waiting], [self.gift.receipt_no])

    def test_receiving_takes_them_in_once(self):
        body = {"quantity": "200", "name": "Rice", "unit": "kg", "category": "starches"}
        response = self.client.post(self.url("receive-donation", pk=self.gift.pk), body, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["item"]["on_hand"], "200")
        self.assertEqual(response.data["movement"]["donation"], self.gift.receipt_no)
        self.assertEqual(self.client.get(self.url("donated-goods")).data, [])
        again = self.client.post(self.url("receive-donation", pk=self.gift.pk), body, format="json")
        self.assertEqual(again.data["code"], "received")


class EquipmentAndMealTests(LogisticsCase):
    def test_equipment_moves_through_its_states_and_is_audited(self):
        response = self.client.post(
            self.url("equipment"),
            {"name": "PA system", "category": "sound", "supplier": "Sound Masters"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.client.patch(self.url("equipment-item", pk=response.data["id"]), {"status": "delivered"}, format="json")
        self.assertEqual(Equipment.objects.get().status, "delivered")
        self.assertIn("delivered", AuditLog.objects.filter(action="logistics.equipment.update").get().summary)

    def test_equipment_cannot_point_at_another_events_budget(self):
        from finance.services import propose_line

        line = propose_line(event=self.other_event, user=self.logistics, category="sound",
                            description="PA", unit_cost=100, tender="USD")
        response = self.client.post(self.url("equipment"), {"name": "PA", "budget_line": line.pk}, format="json")
        self.assertEqual(response.status_code, 404)

    def test_setting_a_meal_twice_replaces_it(self):
        body = {"day": str(DAY), "sitting": "lunch", "group": "Everyone", "menu": "Rice and beef", "servings": 900}
        self.assertEqual(self.client.post(self.url("meals"), body, format="json").status_code, 201)
        body["menu"] = "Sadza and chicken"
        self.assertEqual(self.client.post(self.url("meals"), body, format="json").status_code, 200)
        self.assertEqual(Meal.objects.get().menu, "Sadza and chicken")
