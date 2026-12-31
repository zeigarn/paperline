# 9. The browser asks again

**Situation.** The page of a run should show progress without reloading.

**Decision.** The browser asks for an active run every two seconds and stops when it has ended.

**Why.** A push channel (server-sent events or WebSockets) needs an open connection for each tab, a way
to pass events from the worker to the right API process, and rules for reconnecting and for missed
events. A step takes seconds or minutes, so two seconds are not noticeable.

**What it costs.** Requests without news, one small query every two seconds for each open page.

**When something else is better.** Hundreds of people who watch runs at the same time. Then the event
log of a run is a good source for server-sent events, because its entries have an order.
