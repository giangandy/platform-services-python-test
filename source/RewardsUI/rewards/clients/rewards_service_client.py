import requests


class RewardsServiceClient:

    def __init__(self):
        self.rewardsservice_url = "http://rewardsservice:7050"
        self.rewards_url = f"{self.rewardsservice_url}/rewards"
        self.orders_url = f"{self.rewardsservice_url}/orders"
        self.customers_url = f"{self.rewardsservice_url}/customers"

    def get_rewards(self):
        response = requests.get(self.rewards_url)
        response.raise_for_status()
        return response.json()

    def add_order(self, email_address, order_total):
        payload = {
            "email_address": email_address,
            "order_total": order_total
        }
        response = requests.post(self.orders_url, json=payload)
        response.raise_for_status()
        return response.json() if response.content else None

    def get_user_rewards(self, email_address=None):
        if email_address:
            response = requests.get(self.customers_url, params={"email_address": email_address})
        else:
            response = requests.get(self.customers_url)
        response.raise_for_status()
        return response.json()
