import json
import tornado.web
import re

from pymongo import MongoClient
from tornado.escape import json_decode

EMAIL_PATTERN = r"[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)*"

class OrdersHandler(tornado.web.RequestHandler):

    def initialize(self):
        self.client = MongoClient("mongodb", 27017)
        self.db = self.client["Rewards"]


    def calculate_customer_rewards(self, email_address, earned_reward_points):
        """
        Calculate a customer's rewards data 

        Arguments:
            email_address: The email address of the customer
            earned_reward_points: The reward points earned by the customer

        Returns:
            A dictionary of the customer's rewards data

        Raises:
            
        """

        rewards = list(self.db.rewards.find({}, {"_id": 0}))
        self.write(json.dumps(rewards))





    async def post(self):

        self.set_header("Content-Type", "application/json")

        try:
            data = json_decode(self.request.body)
            self.write({"received_data": data})

            email_address = data.get("email_address")
            order_total = data.get("order_total")

        except (ValueError, TypeError):
            self.set_status(400)
            self.write({"error": "Invalid JSON payload"})
            return

        # Error handling for missing or invalid fields
        if not email_address or order_total is None:
            self.set_status(400)
            self.write({"error": "Both 'email_address' and 'order_total' are required!"})
            return

        if not re.fullmatch(EMAIL_PATTERN, email_address):
            self.set_status(400)
            self.write({"error": "Invalid email address format!"})
            return

        if not isinstance(order_total, (int, float)) or order_total < 0:
            self.set_status(400)
            self.write({"error": "Order total must be a non-negative number!"})
            return

        # For each dollar a customer spends, the customer will earn 1 reward point (e.g., $100.80 -> 100 points)
        earned_reward_points = int(order_total)

        # Calculate the customer rewards data
        customer_rewards = self.calculate_customer_rewards(email_address, earned_reward_points)       
