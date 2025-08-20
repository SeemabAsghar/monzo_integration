import frappe
import requests
import urllib.parse
from frappe.utils import now_datetime, add_to_date


@frappe.whitelist()
def start_oauth_flow(docname):
	doc = frappe.get_doc("Monzo Settings", docname)
	
	auth_url = (
		f"https://auth.monzo.com/?response_type=code&"
		f"client_id={doc.client_id}&"
		f"redirect_uri={doc.redirect_url}&"
		f"state={docname}"
	)
	return auth_url

# @frappe.whitelist()
# def start_oauth_flow(docname):
#     doc = frappe.get_doc("Monzo Settings", docname)

#     params = {
#         "client_id": doc.client_id,
#         "redirect_uri": doc.redirect_url,
#         "response_type": "code",
#         "state": docname
#     }

#     auth_url = "https://auth.monzo.com/?" + urllib.parse.urlencode(params)
#     return auth_url


@frappe.whitelist(allow_guest=True)
def oauth_callback():
	try:
		code = frappe.form_dict.get("code")
		state = frappe.form_dict.get("state")

		doc = frappe.get_doc("Monzo Settings", "Monzo Settings")
		payload = {
			"grant_type": "authorization_code",
			"code": code,
			"redirect_uri": doc.redirect_url,
			"client_id": doc.client_id,
			"client_secret": doc.get_password('client_secret')
		}

		res = requests.post("https://api.monzo.com/oauth2/token", data=payload)
		if res.status_code == 200:
			token_data = res.json()
			doc.access_token = token_data["access_token"]
			doc.refresh_token = token_data["refresh_token"]
			doc.token_expiry = add_to_date(now_datetime(), seconds=token_data["expires_in"])
			doc.status = "Authorized"
			doc.save(ignore_permissions=True)
			frappe.db.commit()
   
			frappe.local.response["type"] = "redirect"
			frappe.local.response["location"] = f"/app/monzo-settings/{state}"
		else:
			frappe.throw(f"Token exchange failed: {res.text}")

	except Exception as e:
			frappe.log_error(
				"Traceback{0}, \n Error{0}".format(frappe.get_traceback(), str(e)),
				f"Error In monza oauth call back",
			)