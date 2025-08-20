import frappe
import requests
from frappe.utils import now_datetime, add_to_date, get_datetime, datetime

@frappe.whitelist()
def fetch_transactions():
    doc = frappe.get_single("Monzo Settings")
    
    # Check expiry
    if not doc.token_expiry or get_datetime(doc.token_expiry) <= now_datetime():
        frappe.log_error("Access token expired or missing — starting refresh", "Monzo Debug")
        refresh_monzo_token(doc)
    else:
        frappe.log_error("Access token still valid — no refresh needed", "Monzo Debug")

    headers = {
        "Authorization": f"Bearer {doc.get_password('access_token')}"
    }

    account_id = doc.account_id
    start_date = datetime.datetime(2022, 8, 26, 14, 3, 59)  # account creation date
    end_date = datetime.datetime.utcnow()
    chunk_size = datetime.timedelta(days=365)

    current_start = start_date
    while current_start < end_date:
        current_end = min(current_start + chunk_size, end_date)

        res = requests.get(
            "https://api.monzo.com/transactions",
            headers=headers,
            params={
                "account_id": account_id,
                "since": current_start.isoformat() + "Z",
                "before": current_end.isoformat() + "Z",
                "limit": 100,
                "expand[]": "merchant"
            }
        )

        frappe.log_error(f"Chunk {current_start} → {current_end}, got {len(res.json().get('transactions', []))} txns", "Monzo Chunk Fetch")

        if res.status_code != 200:
            frappe.log_error(f"STATUS CODE: {res.status_code}\nRESPONSE TEXT: {res.text}", "Failed to fetch transactions")
            frappe.throw(f"Transaction fetch failed with status {res.status_code}")

        # Process each txn
        for txn in res.json().get("transactions", []):
            if not frappe.db.exists("Bank Transaction", {"custom_monzo_transaction_id": txn["id"]}):
                status = "Settled" if txn.get("settled") else "Pending"
                merchant = txn.get("merchant") or {}

                bank_account = frappe.db.get_value(
                    "Bank Account",
                    {"custom_monzo_account_id": txn.get("account_id")},
                    "name"
                )

                frappe.get_doc({
                    "doctype": "Bank Transaction",
                    "custom_monzo_transaction_id": txn["id"],
                    "custom_monzo_account_id": txn.get("account_id"),
                    "description": txn.get("description"),
                    "currency": txn.get("currency"),
                    "date": txn.get("created")[:10],
                    "transaction_type": txn.get("category"),
                    "status": status,
                    "bank_account": bank_account,
                    "company": frappe.defaults.get_user_default("Company"),
                    "deposit": txn["amount"]/100 if txn["amount"] > 0 else 0,
                    "withdrawal": abs(txn["amount"]/100) if txn["amount"] < 0 else 0,
                    "transaction_id": txn["id"], 
                    "bank_party_name": merchant.get("name") or txn.get("description"),
                    "bank_party_account_number": merchant.get("id"),
                }).insert(ignore_permissions=True)

        current_start = current_end

 
def refresh_monzo_token(doc):
    frappe.log_error("Refresh token function triggered", "Monzo Debug")
    frappe.log_error(f"Old access token: {doc.get_password('access_token')}", "Monzo Debug")
    frappe.log_error(f"Old refresh token: {doc.get_password('refresh_token')}", "Monzo Debug")

    res = requests.post(
        "https://api.monzo.com/oauth2/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": doc.get_password("refresh_token"),
            "client_id": doc.client_id,
            "client_secret": doc.get_password("client_secret")
        }
    )

    frappe.log_error(f"Refresh token response: {res.status_code} {res.text}", "Monzo Debug")

    if res.status_code != 200:
        frappe.throw(f"Failed to refresh token: {res.text}")

    token_data = res.json()
    frappe.log_error(f"Parsed token data: {token_data}", "Monzo Debug")

    doc.set_password("access_token", token_data["access_token"])
    doc.set_password("refresh_token", token_data["refresh_token"])
    doc.token_expiry = add_to_date(now_datetime(), seconds=token_data.get("expires_in", 0))
    doc.save(ignore_permissions=True)
    frappe.db.commit()

    frappe.log_error(f"New token expiry: {doc.token_expiry}", "Monzo Debug")

