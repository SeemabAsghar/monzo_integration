frappe.ui.form.on('Monzo Settings', {
    refresh(frm) {
        frm.add_custom_button('Fetch Transactions', function () {
            frappe.call({
                method: 'monzo_integration.api.transactions.fetch_transactions',
                callback: function(r) {
                    if (!r.exc) {
                        frappe.msgprint('Transactions fetched successfully');
                    }
                }
            });
        });

        frm.add_custom_button('Authorize Monzo', () => {
            frappe.call({
                method: 'monzo_integration.api.oauth.start_oauth_flow',
                args: {
                    docname: frm.doc.name
                },
                callback(r) {
                    if (r.message) {
                        window.location.href = r.message;
                    }
                }
            });
        });
    }
});

