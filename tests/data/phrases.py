"""Fixture phrases pinning the scoring marker lists (R12, G23)."""

# (marker name, phrase that must trigger it; each >= 4 words)
AMYGDALA_HITS = [
    ("absolute", "you must never commit secrets here"),
    ("absolute", "always run the linter first please"),
    ("incident", "that deploy broke the whole checkout"),
    ("incident", "there was an outage last night"),
    ("incident", "we had data loss on the replica"),
    ("critical", "this is a critical path for billing"),
    ("critical", "urgent fix needed for the login page"),
    ("critical", "a security hole in the upload handler"),
    ("correction", "no, that's wrong about the schema"),
    ("decision", "we decided to use sqlite for storage"),
    ("remember", "please remember this for the next session"),
    ("error", "the build throws an error on startup"),
    ("deadline", "the deadline for the beta is close"),
    ("causal", "tests flaked because the clock drifted"),
    ("deprecation", "the v1 endpoint is deprecated now"),
    ("emphasis", "do NOT TOUCH the production config"),
    ("dead_end", "Rejected approach: websockets for sync. Too complex."),
]

# Plain chatter: amygdala must be 0.
NEUTRAL = [
    "sounds good thanks",
    "ok let me look at that file",
    "the weather is nice today in the office",
]

# (text, quantitative?) - unit handling, longest suffix first.
QUANTITY = [
    ("the request took 250 ms on average", True),
    ("latency is 3 seconds at p99", True),
    ("cache hit rate reached 95%", True),
    ("the plan costs $20 per seat", True),
    ("we serve 1200 rps at peak", True),
    ("it waited for 5 minutes then retried", True),
    ("we have 3 seconds-ish of grace", True),
    ("the word seconds alone is not a number", False),
    ("version 5 sails along nicely", False),
    ("we met on the 5th of may", False),
]

# (text, expected kind)
CLASSIFY = [
    ("I'm the tech lead for the payments team", "identity"),
    ("my role is release manager", "identity"),
    ("run the migrations then restart the worker", "procedural"),
    ("to deploy, push a tag and wait for CI", "procedural"),
    ("the api uses sqlite because it is embedded", "semantic"),
    ("we decided on postgres for analytics", "semantic"),
    ("went for a walk and chatted with bob", "episodic"),
    ("lunch was late today", "episodic"),
]

# Durable without affect: (text) with amygdala 0 but durability >= 0.45.
DURABLE_NO_AFFECT = [
    "I'm the tech lead for the billing service",
    "the p99 latency is 250 ms for search",
    "naming convention for branches is feat slash slug",
]

# Negative knowledge (issue #8, ADR 0015): must be promoted by observe() and stored.
DEAD_ENDS = [
    "Rejected approach: websockets for sync. Too complex.",
    "Tried approach A, did not work.",
    "Dead end: the polling approach hit rate limits.",
    "Ruled out GraphQL for this service since the schema churns weekly.",
    "We tried Redis for the session cache but it lost data on restart, so we rejected it.",
    "We decided against using Redis because it kept losing sessions.",
    "Gave up on the vendored fork; the patches never applied cleanly.",
    "Abandoned the cron approach for the nightly export.",
    "The retry approach never worked against the throttled endpoint.",
    "We tried Redis for locks but it kept dropping sessions.",
    "Tried Celery but it kept losing tasks",
    "Tried caching at the CDN, and it failed because of cookie variance",
]

# Mentions "tried", "failed", "rejected" and the like without rejecting an approach: must not
# match the dead-end marker (and must not be promoted by it).
NOT_DEAD_ENDS = [
    "I tried to open the file and it was fine",
    "I tried the new cafe but it was closed today",
    "the unit test failed to start so I reran it",
    "the build failed on my laptop, will check later",
    "the pull request was rejected by the merge queue",
    "we tried calling him but nobody picked up",
    "tried again after lunch",
    "she was abandoned at the station in the film",
    "We have not ruled out Redis yet.",
    "Please don't abandon the project.",
    "I decided against a coffee.",
    "She gave up on the marathon.",
    "The meeting didn't work for me, I'll reschedule.",
    "We rejected the PR from Bob.",
    "It never worked on my laptop.",
    "I tried the migration but it was too late to ship it.",
    "If it didn't work, we should rule out the cache.",
    "Our deadline ends soon, dead end street.",
    "We did not reject Redis.",
    "Have we ruled out Redis?",
    "Maybe we should abandon the approach if the fix didn't work.",
    "He tried to call but it failed.",
    "we tried this and it failed",
    "// we tried this and it failed",
    'He said "this approach did not work" in the quote from the article.',
]
