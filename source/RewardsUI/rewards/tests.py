from unittest.mock import MagicMock, patch
import requests
from django.test import RequestFactory, SimpleTestCase

from rewards.clients.rewards_service_client import RewardsServiceClient
from rewards.views import RewardsView


class RewardsServiceClientTests(SimpleTestCase):

    def setUp(self):
        self.client = RewardsServiceClient()

    @patch('rewards.clients.rewards_service_client.requests.get')
    def test_get_rewards_success(self, mock_get):
        mock_response = MagicMock()
        mock_response.json.return_value = [{"tier": "A", "points": 100, "rewardName": "5% off"}]
        mock_get.return_value = mock_response

        result = self.client.get_rewards()

        mock_get.assert_called_once_with("http://rewardsservice:7050/rewards")
        mock_response.raise_for_status.assert_called_once()
        self.assertEqual(result[0]["tier"], "A")

    @patch('rewards.clients.rewards_service_client.requests.post')
    def test_add_order_success(self, mock_post):
        mock_response = MagicMock()
        mock_response.json.return_value = {"email_address": "user@test.com", "reward_points": 120}
        mock_post.return_value = mock_response

        result = self.client.add_order("user@test.com", 120.50)

        mock_post.assert_called_once_with(
            "http://rewardsservice:7050/orders",
            json={"email_address": "user@test.com", "order_total": 120.50}
        )
        mock_response.raise_for_status.assert_called_once()
        self.assertEqual(result["reward_points"], 120)

    @patch('rewards.clients.rewards_service_client.requests.get')
    def test_get_user_rewards_all_customers(self, mock_get):
        mock_response = MagicMock()
        mock_response.json.return_value = [{"email_address": "user@test.com"}]
        mock_get.return_value = mock_response

        result = self.client.get_user_rewards()

        mock_get.assert_called_once_with("http://rewardsservice:7050/customers")
        self.assertEqual(len(result), 1)

    @patch('rewards.clients.rewards_service_client.requests.get')
    def test_get_user_rewards_filtered_by_email(self, mock_get):
        mock_response = MagicMock()
        mock_response.json.return_value = {"email_address": "user@test.com", "reward_points": 100}
        mock_get.return_value = mock_response

        result = self.client.get_user_rewards(email_address="user@test.com")

        mock_get.assert_called_once_with(
            "http://rewardsservice:7050/customers",
            params={"email_address": "user@test.com"}
        )
        self.assertEqual(result["email_address"], "user@test.com")


class RewardsViewTests(SimpleTestCase):

    def setUp(self):
        self.factory = RequestFactory()
        self.mock_service_client = MagicMock()
        self.mock_logger = MagicMock()
        self.view = RewardsView.as_view(
            logger=self.mock_logger,
            rewards_service_client=self.mock_service_client
        )

        self.mock_service_client.get_rewards.return_value = [
            {"tier": "A", "points": 100, "rewardName": "5% off purchase"}
        ]

    def test_get_all_customers_and_tiers(self):
        self.mock_service_client.get_user_rewards.return_value = [
            {
                "email_address": "customer01@gmail.com",
                "reward_points": 100,
                "reward_tier": "A",
                "reward_tier_name": "5% off purchase",
                "next_reward_tier": "B",
                "next_reward_tier_name": "10% off purchase",
                "next_rewards_tier_progress": 0.5
            }
        ]

        request = self.factory.get('/rewards/')
        response = self.view(request)

        self.assertEqual(response.status_code, 200)
        self.mock_service_client.get_user_rewards.assert_called_once_with(email_address=None)
        self.assertEqual(response.context_data['user_rewards'][0]['formatted_progress'], "50%")

    def test_get_filtered_customer_single_dict_response(self):
        self.mock_service_client.get_user_rewards.return_value = {
            "email_address": "customer01@gmail.com",
            "reward_points": 300,
            "reward_tier": "C",
            "reward_tier_name": "15% off",
            "next_reward_tier": None,
            "next_reward_tier_name": None,
            "next_rewards_tier_progress": None
        }

        request = self.factory.get('/rewards/', {'email_address': 'customer01@gmail.com'})
        response = self.view(request)

        self.assertEqual(response.status_code, 200)
        self.mock_service_client.get_user_rewards.assert_called_once_with(email_address='customer01@gmail.com')
        self.assertEqual(len(response.context_data['user_rewards']), 1)
        self.assertEqual(response.context_data['user_rewards'][0]['formatted_progress'], "Max Tier")

    def test_get_customer_not_found_shows_warning(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 404
        mock_resp.json.return_value = {"error": "email_address not found!"}
        self.mock_service_client.get_user_rewards.side_effect = requests.exceptions.HTTPError(response=mock_resp)

        request = self.factory.get('/rewards/', {'email_address': 'missing@gmail.com'})
        response = self.view(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context_data['user_rewards'], [])
        self.assertEqual(response.context_data['warning_message'], "email_address not found!")

    def test_post_valid_order_redirects(self):
        request = self.factory.post('/rewards/', {
            'email_address': 'customer01@gmail.com',
            'order_total': '150.75'
        })
        response = self.view(request)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, '/rewards/')
        self.mock_service_client.add_order.assert_called_once_with(
            email_address='customer01@gmail.com',
            order_total=150.75
        )

    def test_post_missing_fields_shows_error(self):
        self.mock_service_client.get_user_rewards.return_value = []

        request = self.factory.post('/rewards/', {'email_address': '', 'order_total': ''})
        response = self.view(request)

        self.assertEqual(response.status_code, 200)
        self.assertIn("required", response.context_data['error_message'])
        self.mock_service_client.add_order.assert_not_called()

    def test_post_negative_order_total_shows_error(self):
        self.mock_service_client.get_user_rewards.return_value = []

        request = self.factory.post('/rewards/', {
            'email_address': 'customer01@gmail.com',
            'order_total': '-25.00'
        })
        response = self.view(request)

        self.assertEqual(response.status_code, 200)
        self.assertIn("non-negative number", response.context_data['error_message'])
        self.mock_service_client.add_order.assert_not_called()

    def test_post_service_connection_error_shows_error(self):
        self.mock_service_client.add_order.side_effect = requests.exceptions.ConnectionError("Connection refused")
        self.mock_service_client.get_user_rewards.return_value = []

        request = self.factory.post('/rewards/', {
            'email_address': 'customer01@gmail.com',
            'order_total': '50.00'
        })
        response = self.view(request)

        self.assertEqual(response.status_code, 200)
        self.assertIn("Could not connect to RewardsService", response.context_data['error_message'])
