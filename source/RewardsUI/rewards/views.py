import logging
import requests

from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.views.generic.base import TemplateView

from rewards.clients.rewards_service_client import RewardsServiceClient


class RewardsView(TemplateView):
    template_name = 'index.html'
    logger = logging.getLogger(__name__)
    rewards_service_client = RewardsServiceClient()

    def __init__(self, logger=None, rewards_service_client=None, **kwargs):
        super().__init__(**kwargs)
        if logger is not None:
            self.logger = logger
        if rewards_service_client is not None:
            self.rewards_service_client = rewards_service_client

    def get(self, request, *args, **kwargs):
        context = self.get_context_data(**kwargs)

        try:
            rewards_data = self.rewards_service_client.get_rewards()
            context['rewards_data'] = rewards_data
        except requests.exceptions.RequestException as e:
            self.logger.error(f"Error fetching reward tiers: {e}")
            context['rewards_data'] = []
            context['error_message'] = "Unable to load Reward Tiers from RewardsService."

        email_address = request.GET.get('email_address', '').strip()
        context['search_email'] = email_address
        self._load_user_rewards(context, email_address)

        return TemplateResponse(
            request,
            self.template_name,
            context
        )

    def post(self, request, *args, **kwargs):
        context = self.get_context_data(**kwargs)
        email_address = request.POST.get('email_address', '').strip()
        order_total = request.POST.get('order_total', '').strip()

        if not email_address or not order_total:
            context['error_message'] = "Both email address and order total are required."
            return self._render_with_error(request, context)

        try:
            total_float = float(order_total)
            if total_float < 0:
                raise ValueError("Order total must be non-negative.")

            self.rewards_service_client.add_order(
                email_address=email_address,
                order_total=total_float
            )
            self.logger.info(f"Order of ${total_float:.2f} submitted for {email_address}")
            return redirect(request.path)

        except ValueError:
            context['error_message'] = "Order total must be a valid non-negative number."
        except requests.exceptions.HTTPError as e:
            self.logger.error(f"HTTP error submitting order: {e}")
            api_error = self._extract_api_error(e.response)
            context['error_message'] = api_error or f"Failed to submit order (Status {e.response.status_code})."
        except requests.exceptions.RequestException as e:
            self.logger.error(f"Connection error submitting order: {e}")
            context['error_message'] = "Could not connect to RewardsService to submit the order."

        return self._render_with_error(request, context)

    def _render_with_error(self, request, context):
        try:
            context['rewards_data'] = self.rewards_service_client.get_rewards()
        except requests.exceptions.RequestException:
            context['rewards_data'] = []

        self._load_user_rewards(context)
        return TemplateResponse(
            request,
            self.template_name,
            context
        )

    def _load_user_rewards(self, context, search_email=None):
        try:
            query_email = search_email if search_email else None
            data = self.rewards_service_client.get_user_rewards(email_address=query_email)
            user_rewards = data if isinstance(data, list) else ([data] if data else [])

            for user in user_rewards:
                progress = user.get('next_rewards_tier_progress')
                if isinstance(progress, (int, float)):
                    user['formatted_progress'] = f"{round(progress * 100)}%"
                else:
                    user['formatted_progress'] = "Max Tier"

            context['user_rewards'] = user_rewards

        except requests.exceptions.HTTPError as e:
            context['user_rewards'] = []
            api_error = self._extract_api_error(e.response)
            if e.response.status_code in (400, 404) and search_email:
                context['warning_message'] = api_error or f"No customer found for '{search_email}'."
            else:
                self.logger.error(f"HTTP error fetching user rewards: {e}")
                context.setdefault('error_message', api_error or "Unable to load User Rewards.")
        except requests.exceptions.RequestException as e:
            self.logger.error(f"Connection error fetching user rewards: {e}")
            context['user_rewards'] = []
            context.setdefault('error_message', "Unable to connect to RewardsService.")

    @staticmethod
    def _extract_api_error(response):
        try:
            return response.json().get("error")
        except Exception:
            return None
