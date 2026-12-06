import { clauses, paragraph, section } from "../../blocks";
import { LEGAL_PARTY, LEGAL_PERIODS } from "../../config";
import { TERMS_HEADINGS } from "../headings";

const { refundPolicy } = LEGAL_PARTY;

export const TERMS_MONEY = [
  section(
    "fees",
    TERMS_HEADINGS,
    clauses(
      ["Pricing.", "Paid plans are charged per chart: each visit note the Service reads for the first time counts once. Complete, which includes every feature, is 50 cents per chart, as shown on our pricing page. Enterprise includes the same features at a rate per chart arranged with us and stated in your Order. A practice on an earlier plan keeps that plan’s rate until it moves to another. Reading a note again does not count again."],
      ["Payment.", `You authorize us, and our payment processors Stripe and PayPal, to charge the payment method you provide for all fees when due. Charts read during a monthly period are charged at the end of that period. If your plan or rate changes during a period, each chart is charged at the rate in force when it was read. Invoiced fees are due within ${LEGAL_PERIODS.invoiceDays} days of the invoice date unless your Order says otherwise.`],
      ["Automatic renewal.", "Paid subscriptions renew automatically each month unless you cancel before the end of the current period."],
      ["Cancellation.", "You may cancel at any time in the Service’s billing settings or by writing to us. Cancellation takes effect at the end of the current period, you keep access until then, and charts read until then are charged at the end of it."],
      ["Refunds.", refundPolicy],
      ["Taxes.", "Fees do not include taxes. You are responsible for sales, use, value-added and similar taxes on your purchase, other than taxes on our net income. Where we must collect them, we will add them to your invoice unless you give us a valid exemption certificate."],
      ["Price changes.", `We may change prices for future periods by giving you at least ${LEGAL_PERIODS.priceNoticeDays} days’ notice by email or in the Service. A change applies from your first renewal after the notice period. If you do not agree, you may cancel before it takes effect. A lower price may apply sooner.`],
      ["Late payment.", `If a payment fails or is overdue, we will tell you. If it remains unpaid ${LEGAL_PERIODS.paymentNoticeDays} days after that notice, we may suspend the Service until it is paid. Suspension for non-payment does not delete Customer Data.`],
      ["Billing disputes.", `If you dispute a charge in good faith, tell us within ${LEGAL_PERIODS.disputeDays} days of the charge and pay any undisputed amount. We will work with you to resolve it promptly.`],
    ),
    paragraph(
      "Payment processors receive only the billing contact details, practice or organization name and payment information needed to take payment. We never send PHI to payment processors. Card and bank account details are entered with the processor and are not stored by us.",
    ),
  ),
];
