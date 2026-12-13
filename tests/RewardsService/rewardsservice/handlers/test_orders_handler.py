import json
import tornado.web
import mongomock

from unittest.mock import patch
from tornado.testing import AsyncHTTPTestCase
from rewardsservice.handlers import orders_handler

class TestOrdersHandler(AsyncHTTPTestCase): 

    def get_app(self):
        return tornado.web.Application([
            (r"/orders", orders_handler.OrdersHandler),
            (r"/customers", orders_handler.CustomersHandler),
        ])

    def setUp(self):
        super().setUp()
        self.mock_client = mongomock.MongoClient()
        self.mock_db = self.mock_client["Rewards"]

        self.mock_db.rewards.insert_many([
            {"tier": "A", "rewardName": "5% off purchase", "points": 100},
            {"tier": "B", "rewardName": "10% off purchase", "points": 200},
            {"tier": "C", "rewardName": "15% off purchase", "points": 300},
        ])

        self.db_patcher = patch.object(orders_handler, "db", self.mock_db)
        self.db_patcher.start()

    def tearDown(self):
        self.db_patcher.stop()
        super().tearDown()



    ### ENDPOINT 1 TESTS ###
    def test_accept_new_customer_tier_none(self):
        """accept/calculate/store new customer who does not meet the first tier yet"""
        payload = {"email_address": "customer01@gmail.com", "order_total": 10.80}
        response = self.fetch("/orders", method="POST", body=json.dumps(payload))

        self.assertEqual(response.code, 200)
        body = json.loads(response.body)

        self.assertEqual(body, {
            "email_address": "customer01@gmail.com",
            "reward_points": 10,
            "reward_tier": None,
            "reward_tier_name": None,
            "next_reward_tier": "A",
            "next_reward_tier_name": "5% off purchase",
            "next_rewards_tier_progress": 0.9,
        })

        customer_data = self.mock_db.customers.find_one({"email_address": "customer01@gmail.com"}, {"_id": 0})
        self.assertIsNotNone(customer_data)
        self.assertEqual(customer_data, body)

    def test_accept_new_customer_tier_a(self):
        """accept/calculate/store new customer who meets tier A"""
        payload = {"email_address": "customer01@gmail.com", "order_total": 101.80}
        response = self.fetch("/orders", method="POST", body=json.dumps(payload))

        self.assertEqual(response.code, 200)
        body = json.loads(response.body)

        self.assertEqual(body, {
            "email_address": "customer01@gmail.com",
            "reward_points": 101,
            "reward_tier": "A",
            "reward_tier_name": "5% off purchase",
            "next_reward_tier": "B",
            "next_reward_tier_name": "10% off purchase",
            "next_rewards_tier_progress": 0.99,
        })

        customer_data = self.mock_db.customers.find_one({"email_address": "customer01@gmail.com"}, {"_id": 0})
        self.assertIsNotNone(customer_data)
        self.assertEqual(customer_data, body)

    def test_accept_existing_customer_tier_b(self):
        """accept/calculate/store existing customer who meets tier B"""
        payload = {"email_address": "customer01@gmail.com", "order_total": 101.80}

        # first order
        self.fetch("/orders", method="POST", body=json.dumps(payload))

        # second order
        response = self.fetch("/orders", method="POST", body=json.dumps(payload))

        self.assertEqual(response.code, 200)
        body = json.loads(response.body)

        self.assertEqual(body, {
            "email_address": "customer01@gmail.com",
            "reward_points": 202,
            "reward_tier": "B",
            "reward_tier_name": "10% off purchase",
            "next_reward_tier": "C",
            "next_reward_tier_name": "15% off purchase",
            "next_rewards_tier_progress": 0.98,
        })

        customer_data = self.mock_db.customers.find_one({"email_address": "customer01@gmail.com"}, {"_id": 0})
        self.assertIsNotNone(customer_data)
        self.assertEqual(customer_data, body)

    def test_accept_new_customer_tier_top(self):
        """accept/calculate/store new customer who reached the top rewards tier"""
        payload = {"email_address": "customer01@gmail.com", "order_total": 1001.80}
        response = self.fetch("/orders", method="POST", body=json.dumps(payload))

        self.assertEqual(response.code, 200)
        body = json.loads(response.body)

        self.assertEqual(body, {
            "email_address": "customer01@gmail.com",
            "reward_points": 1001,
            "reward_tier": "C",
            "reward_tier_name": "15% off purchase",
            "next_reward_tier": None,
            "next_reward_tier_name": None,
            "next_rewards_tier_progress": None,
        })

        customer_data = self.mock_db.customers.find_one({"email_address": "customer01@gmail.com"}, {"_id": 0})
        self.assertIsNotNone(customer_data)
        self.assertEqual(customer_data, body)

    def test_invalid_json_payload(self):
        """bad payload is posted"""
        response = self.fetch("/orders", method="POST", body="bad payload")

        self.assertEqual(response.code, 400)
        body = json.loads(response.body)

        self.assertEqual(body, {"error": "Invalid JSON payload"})

    def test_missing_field(self):
        """order total is missing from payload"""
        payload = {"email_address": "customer01@gmail.com"}
        response = self.fetch("/orders", method="POST", body=json.dumps(payload))

        self.assertEqual(response.code, 400)
        body = json.loads(response.body)

        self.assertEqual(body, {"error": "Both 'email_address' and 'order_total' are required!"})

    def test_invalid_email_address(self):
        """email address is in an invalid format"""
        payload = {"email_address": "customer01gmail.com", "order_total": 101.80}
        response = self.fetch("/orders", method="POST", body=json.dumps(payload))

        self.assertEqual(response.code, 400)
        body = json.loads(response.body)

        self.assertEqual(body, {"error": "Invalid email address format!"})

    def test_invalid_order_total(self):
        """order total is in an invalid format"""
        for order_total in [-10.80, "10.80"]:
            payload = {"email_address": "customer01@gmail.com", "order_total": order_total}
            response = self.fetch("/orders", method="POST", body=json.dumps(payload))

            self.assertEqual(response.code, 400)
            body = json.loads(response.body)

            self.assertEqual(body, {"error": "Order total must be a non-negative number!"})



    ### ENDPOINT 2 TESTS ###
    def test_get_customer_success(self):
        """return existing customer's rewards data"""
        payload = {"email_address": "customer01@gmail.com", "order_total": 10.80}
        response_post = self.fetch("/orders", method="POST", body=json.dumps(payload))
        response_get = self.fetch("/customers?email_address=customer01@gmail.com")

        self.assertEqual(response_get.code, 200)
        self.assertEqual(json.loads(response_get.body), json.loads(response_post.body))

    def test_get_customer_invalid_email_address(self):
        """email address is in an invalid format"""
        response = self.fetch("/customers?email_address=customer01gmail.com")

        self.assertEqual(response.code, 400)
        body = json.loads(response.body)

        self.assertEqual(body, {"error": "Invalid email address format!"})

    def test_get_customer_not_found(self):
        """customer's email address not found"""
        response = self.fetch("/customers?email_address=customer01@gmail.com")

        self.assertEqual(response.code, 404)
        body = json.loads(response.body)

        self.assertEqual(body, {"error": "email_address not found!"})



    ### ENDPOINT 3 TESTS ###
    def test_get_all_customer_success(self):
        """return all existing customer's rewards data"""
        payload1 = {"email_address": "customer01@gmail.com", "order_total": 10.80}
        response_post1 = self.fetch("/orders", method="POST", body=json.dumps(payload1))

        payload2 = {"email_address": "customer02@gmail.com", "order_total": 100.80}
        response_post2 = self.fetch("/orders", method="POST", body=json.dumps(payload2))

        payload3 = {"email_address": "customer03@gmail.com", "order_total": 100.80}
        response_post3 = self.fetch("/orders", method="POST", body=json.dumps(payload3))

        response_get = self.fetch("/customers")

        self.assertEqual(response_get.code, 200)
        body = json.loads(response_get.body)

        self.assertEqual(len(body), 3)
        self.assertIn(json.loads(response_post1.body), body)
        self.assertIn(json.loads(response_post2.body), body)
        self.assertIn(json.loads(response_post3.body), body)

    def test_get_all_customer_success_empty(self):
        """return all existing customer's rewards data if empty"""
        response_get = self.fetch("/customers")

        self.assertEqual(response_get.code, 200)
        body = json.loads(response_get.body)

        self.assertEqual(len(body), 0)
        self.assertEqual(body, [])
    