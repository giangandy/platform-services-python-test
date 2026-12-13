import json
import tornado.web
import re

from pymongo import MongoClient
from tornado.escape import json_decode

EMAIL_PATTERN = r"[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)*"

client = MongoClient("mongodb", 27017)
db = client["Rewards"]

class OrdersHandler(tornado.web.RequestHandler):

    def calculate_customer_rewards(self, email_address, earned_reward_points):
        """
        Calculate a customer's rewards data 

        Arguments:
            email_address: The email address of the customer
            earned_reward_points: The reward points earned by the customer

        Returns:
            customer_rewards_data: A dictionary of the customer's rewards data

        Raises: None
        """

        # Find a customer's data and calculate total reward points
        customer_data = db.customers.find_one({"email_address": email_address})
        customer_current_reward_points = customer_data["reward_points"] if customer_data else 0
        customer_total_reward_points = customer_current_reward_points + earned_reward_points

        # Sort 'rewards' collection alphabetically by the 'tier' key
        rewards = list(db.rewards.find({}, {"_id": 0}))
        rewards_sorted = sorted(rewards, key=lambda x: x["tier"])

        reward_tier = None
        reward_tier_name = None
        reward_tier_points = 0
        next_reward_tier = None
        next_reward_tier_name = None
        next_reward_tier_progress = None

        for reward in rewards_sorted:
            if customer_total_reward_points >= reward["points"]:
                reward_tier = reward["tier"]
                reward_tier_name = reward["rewardName"]
                reward_tier_points = reward["points"]
            else:
                next_reward_tier = reward["tier"]
                next_reward_tier_name = reward["rewardName"]
                next_reward_tier_progress = (reward["points"] - customer_total_reward_points) / (reward["points"] - reward_tier_points)
                break

        customer_rewards_data = {
            "email_address": email_address,
            "reward_points": customer_total_reward_points,
            "reward_tier": reward_tier,
            "reward_tier_name": reward_tier_name,
            "next_reward_tier": next_reward_tier,
            "next_reward_tier_name": next_reward_tier_name,
            "next_rewards_tier_progress": next_reward_tier_progress 
        }

        return customer_rewards_data


    async def post(self):

        self.set_header("Content-Type", "application/json")

        try:
            # Endpoint 1: Accept a customer's order data: email adresss and order total
            data = json_decode(self.request.body)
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

        try:
            # Calculate the customer rewards data
            customer_rewards = self.calculate_customer_rewards(email_address, earned_reward_points)
        except ValueError as e:
            self.set_status(500)
            self.write(json.dumps({"error": str(e)}))
            return

        # Endpoint 1: Calculate and store the following customer rewards data into MongoDB
        db.customers.update_one(
            {"email_address": email_address},
            {"$set": customer_rewards},
            upsert=True
        )

        self.set_status(200)
        self.write(json.dumps(customer_rewards))


class CustomersHandler(tornado.web.RequestHandler):

    async def get(self):

        self.set_header("Content-Type", "application/json")
        
        email_address = self.get_argument("email_address", None)

        if email_address is None:

            # Endpoint 3: Return the same rewards data as Endpoint 2 but for all customers.
            all_customers = list(db.customers.find({}, {"_id": 0}))
            self.set_status(200)
            self.write(json.dumps(all_customers))
            return

        if not re.fullmatch(EMAIL_PATTERN, email_address):
            self.set_status(400)
            self.write({"error": "Invalid email address format!"})
            return

        # Endpoint 2: Accept a customer's email address, and return the customer's rewards data 
        # that was stored in Endpoint 1.
        customer_data = db.customers.find_one(
            {"email_address": email_address}, 
            {"_id": 0}
        )

        if not customer_data:
            self.set_status(404)
            self.write({"error": "email_address not found!"})
            return

        self.set_status(200)
        self.write(json.dumps(customer_data))
