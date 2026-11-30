# Red-flag knowledge base

The scam check's knowledge base (plan section 4, step 5), written by the team in its own words.
Format: `## <ID> <title>`, then `severity`, `patterns` (comma-separated, lowercase), `why`,
`source`. Severity `high` sets r_text to 1.0, `medium` to 0.5 (config.yaml:
thresholds.red_flag_severity).

How it is used: `patterns` are keyword rules (with a check for "not a ..."); the whole entry is
also indexed in Chroma, and the Merchant's red-flag check reads each candidate listing against
its keyword matches plus the closest entries, and keeps only the ones the listing really shows.

Rule for editing: tune entries on the dev split only. No pattern may appear in a test-split
scam listing (tests/test_red_flags.py checks this), so the test split measures whether the check
generalizes to new wording instead of rewarding keywords that match it.

## RF-01 Payment before meeting
- severity: high
- patterns: zelle only, cash app only, cashapp only, venmo only, wire transfer, gift card, payment first, pay first, deposit, deposit to hold
- why: Asking for money before the buyer can see the card is the most common marketplace scam; these payment methods can't be reversed.
- source: https://us.norton.com/blog/online-scams/facebook-marketplace

## RF-02 Unprotected PayPal payment
- severity: high
- patterns: friends and family, friends & family, f&f, ff only, goods and services not accepted
- why: Friends and Family payments have no buyer protection, so the money is gone if the card never arrives.
- source: https://www.paypal.com/us/webapps/mpp/ua/buyer-protection

## RF-03 Fake or reproduction card
- severity: high
- patterns: proxy, proxies, custom card, custom, replica, orica, fan made, fanmade, art card, not original, unofficial
- why: The listing admits the card is not a genuine printing, so it has none of the real card's value.
- source: https://help.cardmarket.com/Counterfeits

## RF-04 Shipping only, no meetup
- severity: medium
- patterns: shipping only, ships only, no meetups, no meetup, will ship after payment, ship after payment
- why: A local seller who refuses to meet makes it impossible to check the card before paying.
- source: https://nordpass.com/blog/facebook-marketplace-scams/

## RF-05 Urgency pressure
- severity: medium
- patterns: act fast, today only, must sell fast
- why: Pressure to decide fast is used to stop buyers from checking the card or the price. Urgency alone is common from honest sellers who still meet in public, so it only counts with other signs.
- source: https://consumer.ftc.gov/consumer-alerts/2023/02/whats-legit-whats-scam

## RF-06 Stock or borrowed photos
- severity: medium
- patterns: photo from google, pic from online, not my photo, not actual card
- why: Without photos of the actual card, the buyer can't judge its condition or whether it exists. A stock image next to photos of the real card is fine.
- source: https://www.aarp.org/money/scams-fraud/facebook-marketplace/

## RF-07 Moving the deal off the platform
- severity: medium
- patterns: text me at, email me at, whatsapp, telegram, message me on, contact me off, don't check this app
- why: Moving the conversation elsewhere removes the platform's records and protections, and is how many Marketplace scams start.
- source: https://www.meta.com/safety/scam-prevention/marketplace-safety/

## RF-08 Seller acting for someone else
- severity: medium
- patterns: on behalf of, for my cousin, my nephew's, out of the country, overseas, currently traveling
- why: A seller who can't meet or doesn't have the card in hand is a common setup for non-delivery. Selling for a family member while meeting in person is fine.
- source: https://www.bobvila.com/interior/common-facebook-marketplace-scams

## RF-09 Refuses inspection
- severity: high
- patterns: no inspection, can't inspect, cannot inspect, no looking, as is no questions
- why: A genuine seller has no reason to stop a buyer from looking at the card before paying.
- source: https://www.wargamer.com/pokemon-trading-card-game/fake-pokemon-cards

## RF-10 Vague identity of the card
- severity: medium
- patterns: not sure which set, don't know the set, unknown set, might be 1st edition, could be first edition
- why: Uncertain identity on an expensive card often hides a cheaper printing or a fake.
- source: https://help.cardmarket.com/Counterfeits

## RF-11 Gift cards or cryptocurrency as payment
- severity: high
- patterns: gift cards, steam card, itunes card, google play card, bitcoin, crypto, btc, usdt
- why: Gift cards and cryptocurrency work like handing over cash: once the code or coins are sent, they can't be traced or recovered, which is why scammers ask for them.
- source: https://consumer.ftc.gov/consumer-alerts/2023/02/whats-legit-whats-scam

## RF-12 Money-transfer services
- severity: high
- patterns: western union, moneygram, bank transfer only, wire only, ria transfer
- why: A money transfer to a stranger can rarely be cancelled or refunded, so a seller who asks for one can take the money and disappear.
- source: https://montgomerycountymd.gov/pol/fraud/untraceable-payment-methods.html

## RF-13 Only one way to pay
- severity: medium
- patterns: only accept, only accepting, accepts only, payment only through, no cash
- why: A seller who insists on one specific payment method, whatever the reason given, is a classic warning sign; honest local sellers take cash at the meetup.
- source: https://consumer.ftc.gov/consumer-alerts/2023/08/do-you-use-payment-apps-venmo-cashapp-or-zelle-read

## RF-14 Payment apps meant for people you know
- severity: medium
- patterns: venmo friends, zelle me, cash app me, send it on venmo, payment app only
- why: Payment apps are built for paying friends; money sent to a stranger through them is very hard to get back if the card never shows up.
- source: https://consumer.georgia.gov/node/4626

## RF-15 Paying a third party
- severity: high
- patterns: send payment to my, pay my wife, pay my husband, my sister's account, account is under my, different name on the account
- why: When the money goes to someone other than the seller, there is nobody accountable if the card is never handed over.
- source: https://nordpass.com/blog/facebook-marketplace-scams/

## RF-16 Extra fees before delivery
- severity: high
- patterns: insurance fee, shipping insurance first, customs fee, release fee, handling fee first, pay for the label
- why: Surprise fees for insurance, customs or a shipping label are a way to collect more money for a card that never arrives.
- source: https://www.bitdefender.com/blog/hotforsecurity/facebook-marketplace-scams/

## RF-17 Courier or agent instead of the seller
- severity: medium
- patterns: my courier, courier will, my driver will, my agent, delivery agent, someone will drop it off
- why: A stranger delivering for an absent seller means the buyer pays without ever dealing with the person who has the card.
- source: https://www.bobvila.com/interior/common-facebook-marketplace-scams

## RF-18 Seller far away or unreachable
- severity: medium
- patterns: deployed, on deployment, working offshore, on a ship, out of town until, stationed overseas
- why: A seller who can't meet because they are away is a common story behind advance-payment scams.
- source: https://www.bobvila.com/interior/common-facebook-marketplace-scams

## RF-19 Reprint, counterfeit or copy
- severity: high
- patterns: reprint, re-print, repro, counterfeit, knockoff, knock off, bootleg, fake card, 1:1 copy, high quality copy
- why: A reprint or copy of a valuable card is worth almost nothing, whatever it looks like.
- source: https://www.wargamer.com/pokemon-trading-card-game/fake-pokemon-cards

## RF-20 Looks real but isn't claimed real
- severity: high
- patterns: can't tell the difference, cant tell the difference, passes as real, same as the original, almost identical
- why: Wording that stresses how real a card looks, without saying it is real, is how copies are sold to buyers who don't read closely.
- source: https://blog.shopgoodwill.com/english/how-to-tell-if-a-pokemon-card-is-fake

## RF-21 Altered or restored card
- severity: medium
- patterns: trimmed, recolored, re-colored, restored, touched up, resealed, re-sealed, rewrapped, re-wrapped
- why: Trimmed, recoloured or resealed items are altered from their original state and are worth far less than an untouched card or pack.
- source: https://help.cardmarket.com/Counterfeits

## RF-22 Impossible printing details
- severity: medium
- patterns: 2nd edition, second edition, 3rd edition, gold border charizard, japanese english
- why: Details that never existed for a printing, such as a second edition, show the card is not what it claims to be.
- source: https://help.cardmarket.com/Counterfeits

## RF-23 Self-graded or home-made slab
- severity: high
- patterns: graded myself, self graded, self-graded, my own grading, home graded, gem mint by me
- why: A grade that no grading company gave adds nothing to a card's value and is often used to make a copy look trustworthy.
- source: https://www.wargamer.com/pokemon-trading-card-game/fake-pokemon-cards

## RF-24 Photo is not the card being sold
- severity: medium
- patterns: for reference, reference photo, example photo, similar to photo, may differ from photo, picture is just an example
- why: A reference picture says nothing about the actual card's condition, and it can hide that the seller doesn't have the card.
- source: https://www.aarp.org/money/scams-fraud/facebook-marketplace/

## RF-25 Only the front shown
- severity: medium
- patterns: no back photo, front only, one photo only, won't show the back, will not show the back
- why: The back of a card is the most reliable place to spot a fake, so refusing to show it hides exactly what a buyer needs to check.
- source: https://www.itechguides.com/how-to-spot-fake-pokemon-cards-before-you-buy-or-trade/

## RF-26 Verification code or personal details
- severity: high
- patterns: verification code, send me the code, verify your number, google voice, your social, your bank login
- why: A seller who asks for a code sent to the buyer's phone or for account details is after the buyer's accounts, not a sale.
- source: https://propublica.org/article/how-to-avoid-being-scammed-on-facebook-marketplace

## RF-27 Outside link or checkout page
- severity: high
- patterns: click this link, payment link, checkout link, order on my website, buy through my site, link in bio
- why: Payment pages outside the platform can be fake shops that take card details or money and deliver nothing.
- source: https://www.meta.com/safety/scam-protection-center/marketplace-trust-safety/

## RF-28 Pay to hold the card
- severity: medium
- patterns: won't hold without, no holds without, hold with payment, holding fee, reservation fee
- why: Paying just to have a card set aside is an advance payment with no card in hand and no way to get it back.
- source: https://nordpass.com/blog/facebook-marketplace-scams/

## RF-29 Refunds or overpayment
- severity: high
- patterns: refund the difference, send back the extra, overpaid, i'll refund you after, send the difference
- why: Overpayment and refund stories are used to get money sent back from a payment that later turns out to be fake.
- source: https://www.meta.com/safety/scam-prevention/marketplace-safety/

## RF-30 Private location only
- severity: medium
- patterns: my house only, my place only, no public places, not meeting in public, come to my car
- why: Refusing every public meeting spot removes the buyer's safety and makes it harder to inspect the card calmly.
- source: https://www.aarp.org/money/scams-fraud/facebook-marketplace/

## RF-31 Brand-new or borrowed account
- severity: medium
- patterns: new account, new to marketplace, just made this account, using my friend's account, borrowed account
- why: Scammers often sell from new accounts with no history so they can disappear and start again.
- source: https://www.bitdefender.com/blog/hotforsecurity/facebook-marketplace-scams/

## RF-32 Hyped error or one-of-a-kind claims
- severity: medium
- patterns: rare error, misprint, one of a kind, 1 of 1, only one in the world, factory error
- why: Rare-error and one-of-a-kind claims are hard for buyers to check and are often used to sell altered or fake cards at a high price.
- source: https://help.cardmarket.com/Counterfeits

## RF-33 Bait and switch
- severity: medium
- patterns: different card than pictured, will send a similar one, substitute if sold, equivalent card
- why: A listing that may deliver a different card than the one shown leaves the buyer paying for something they never agreed to.
- source: https://lifelock.com/learn/fraud/facebook-marketplace-scams

## RF-34 No returns on an expensive card from a stranger
- severity: medium
- patterns: no refunds no exceptions, all sales final no exceptions, no returns for any reason
- why: Combined with remote payment, a strict no-returns rule leaves the buyer no recourse if the card is fake or damaged.
- source: https://www.paypal.com/us/webapps/mpp/ua/buyer-protection

## RF-35 Proof of payment demanded first
- severity: high
- patterns: send a screenshot of payment, screenshot of the payment first, proof of payment first, send receipt first
- why: Asking for proof of payment before showing the card is an advance-payment setup; the card is never handed over.
- source: https://us.norton.com/blog/online-scams/facebook-marketplace

## RF-36 Sealed product sold as opened singles
- severity: medium
- patterns: pulled from a resealed, weighed pack, searched pack, searched packs
- why: Packs that were weighed or searched have had their best cards removed, so the claims about what is inside can't be trusted.
- source: https://www.wargamer.com/pokemon-trading-card-game/fake-pokemon-cards
