---
id: incident-2018-04-payment-delay
title: "Incident Note: Slow Payment Confirmation"
type: incident
version: 1
effective_from: 2018-04-17
superseded_on: null
region: all
---

## Summary
On 16 April 2018, card payments took up to 3 hours to be confirmed because of a fault at the payment provider.

## Effect
Orders were approved later than usual on that day. No payment was taken twice. The effect on refunds was not studied.

## Action
An alert now fires when confirmation takes longer than 15 minutes.
