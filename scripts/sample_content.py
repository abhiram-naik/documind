"""Text of the three bundled sample documents (all original, written for this project).

Two of them describe fictional organisations; every name, number and policy is invented for the demo.
`make_samples.py` turns each one into a PDF with one entry of PAGES per PDF page, so the
evaluation set in documind/samples/eval_set.json can point at exact page numbers.
"""

SAMPLES = [
    {
        "slug": "helios-sla",
        "title": "Helios Cloud Service Level Agreement",
        "subtitle": "Fictional company, written as sample data for DocuMind",
        "pages": [
            [
                "1. Overview",
                "This Service Level Agreement (SLA) describes the availability commitments that Helios Cloud "
                "makes for its Compute, Object Storage and Managed Database services. It forms part of the "
                "Helios Cloud Customer Agreement and applies to every paid account. Free-tier accounts are "
                "covered by best effort only and are not eligible for service credits.",
                "2. Definitions",
                "Monthly Uptime Percentage means the total number of minutes in a calendar month, minus the "
                "number of minutes of Downtime, divided by the total number of minutes in that month. Downtime "
                "is any period of one minute or longer during which more than five percent of requests to a "
                "service in a region return server errors. A Service Credit is a dollar credit, calculated as a "
                "percentage of the monthly bill for the affected service, that Helios Cloud applies to a future "
                "invoice. A Region is a set of data centres in one metropolitan area.",
                "Scheduled maintenance is announced at least seven days in advance on the Helios status page "
                "and never exceeds four hours per month. Minutes of scheduled maintenance are not counted as "
                "Downtime.",
            ],
            [
                "3. Availability commitment",
                "Helios Cloud commits to a Monthly Uptime Percentage of at least 99.95% for Compute and "
                "Managed Database, and at least 99.9% for Object Storage. Customers who deploy a Managed "
                "Database in a multi-zone configuration receive a higher commitment of 99.99%.",
                "4. Service credits",
                "If a service misses its commitment in a calendar month, the customer is eligible for a Service "
                "Credit on the bill for that service. A Monthly Uptime Percentage below the commitment but at or "
                "above 99.0% earns a credit of 10%. A Monthly Uptime Percentage below 99.0% but at or above "
                "95.0% earns a credit of 25%. A Monthly Uptime Percentage below 95.0% earns a credit of 50%.",
                "Service Credits are capped at 50% of the monthly bill for the affected service and cannot be "
                "exchanged for cash or a refund. Credits are the sole and exclusive remedy for any failure to "
                "meet the availability commitment.",
            ],
            [
                "5. Support plans and response times",
                "Helios Cloud offers three support plans: Developer, Business and Enterprise. Each incident is "
                "assigned a severity. Severity 1 means a production system is down; Severity 2 means a production "
                "system is seriously degraded; Severity 3 covers general questions and minor issues.",
                "On the Enterprise plan, the first response target is 15 minutes for Severity 1, one hour for "
                "Severity 2 and four hours for Severity 3, around the clock. On the Business plan, the targets "
                "are one hour for Severity 1, four hours for Severity 2 and one business day for Severity 3. "
                "The Developer plan offers email support only, with a first response within two business days "
                "for any severity.",
                "Enterprise customers are also assigned a named Technical Account Manager who runs a quarterly "
                "architecture review.",
            ],
            [
                "6. Exclusions",
                "The availability commitment does not apply to Downtime caused by factors outside the reasonable "
                "control of Helios Cloud, by the customer's own software or misconfiguration, by suspension of an "
                "account for non-payment, or by features labelled preview or beta.",
                "7. How to claim a credit",
                "To receive a Service Credit, the customer must open a support case within 30 days after the end "
                "of the month in which the Downtime occurred. The claim must include the affected region, the "
                "dates and times of each incident, and request logs that show the errors. Helios Cloud reviews "
                "every claim within 15 business days and applies approved credits to the next invoice.",
                "8. Changes to this agreement",
                "Helios Cloud may update this SLA by giving 90 days notice. Changes never reduce the commitment "
                "during a customer's current contract term.",
            ],
        ],
    },
    {
        "slug": "consensus-notes",
        "title": "Distributed Systems Notes: Replication and Consensus",
        "subtitle": "Study notes written as sample data for DocuMind",
        "pages": [
            [
                "Why replicate data?",
                "Systems keep several copies of the same data on different machines for three reasons: to "
                "tolerate machine failures, to serve reads from a copy close to the user, and to spread read "
                "load. The hard part is keeping the copies in agreement while machines crash and networks drop "
                "messages.",
                "Consistency models",
                "Linearizability is the strongest common model: every operation appears to take effect at a "
                "single instant between its start and its end, so the system behaves as if there were one copy. "
                "Sequential consistency only requires that all nodes see operations in the same order, which "
                "need not match real time. Eventual consistency only promises that replicas converge if writes "
                "stop; a read may return stale data in the meantime.",
                "Read-your-writes is a useful session guarantee: after a client writes a value, its own later "
                "reads always see that write, even if other clients may not yet.",
            ],
            [
                "The CAP theorem",
                "The CAP theorem says that when a network partition happens, a replicated system must choose "
                "between consistency and availability. A CP system refuses some requests during a partition so "
                "that it never returns stale data; an AP system keeps answering on both sides of the partition "
                "and repairs conflicts afterwards.",
                "PACELC",
                "PACELC extends CAP to the normal case: if there is a Partition, choose Availability or "
                "Consistency; Else, choose between Latency and Consistency. Even without failures, waiting for "
                "a majority of replicas to acknowledge every write adds latency.",
                "Quorums",
                "With N replicas, a write quorum W and a read quorum R, choosing R + W > N guarantees that every "
                "read quorum overlaps every write quorum, so a read always reaches at least one replica holding "
                "the latest write. A common choice is N = 3, W = 2 and R = 2.",
            ],
            [
                "Raft: leader election",
                "Raft is a consensus algorithm designed to be easier to understand than Paxos. Time is divided "
                "into terms, numbered with increasing integers, and each term begins with an election. A server "
                "is always in one of three states: follower, candidate or leader.",
                "Followers expect regular heartbeats from the leader. If a follower hears nothing for an election "
                "timeout, it becomes a candidate, increments its term, votes for itself and asks the other "
                "servers for votes. A candidate that collects votes from a majority of the cluster becomes the "
                "leader for that term. Each server votes for at most one candidate per term.",
                "To avoid split votes, each server picks its election timeout at random, typically between 150 "
                "and 300 milliseconds, so that one server usually times out first and wins before the others "
                "start their own elections.",
            ],
            [
                "Raft: log replication",
                "The leader accepts client commands, appends them to its log and sends AppendEntries messages to "
                "the followers. An entry is committed once the leader has stored it on a majority of servers; "
                "the leader then applies it to its state machine and replies to the client. A cluster of five "
                "servers can therefore keep working with two servers down.",
                "Each AppendEntries message carries the index and term of the entry just before the new ones. A "
                "follower rejects the message if its log does not contain that entry, and the leader retries "
                "with earlier entries until the logs match. This consistency check keeps all logs identical up "
                "to the commit point.",
                "Snapshots",
                "Logs cannot grow forever. Each server periodically writes a snapshot of its state machine and "
                "discards the log entries the snapshot covers. A leader sends an InstallSnapshot message to a "
                "follower that has fallen too far behind.",
            ],
        ],
    },
    {
        "slug": "northwind-handbook",
        "title": "Northwind Labs Employee Handbook",
        "subtitle": "Fictional company, written as sample data for DocuMind",
        "pages": [
            [
                "Welcome to Northwind Labs",
                "This handbook explains how we work together. It applies to every full-time employee. Contractors "
                "follow the terms of their own agreements. If anything here is unclear, ask the People team on "
                "the #ask-people channel.",
                "Working hours",
                "We are a flexible company. Core collaboration hours are 11:00 to 16:00 in your local time zone; "
                "please be reachable during these hours and schedule meetings inside them. Outside core hours you "
                "can arrange your day as you like, as long as you work about 40 hours per week.",
                "Remote work",
                "Employees may work remotely for up to three days per week. Teams agree on at least one shared "
                "office day so that people meet in person. Working from another country for more than 30 days in "
                "a year needs written approval from the People team, because of tax and visa rules.",
            ],
            [
                "Paid time off",
                "Every full-time employee receives 24 days of paid annual leave per calendar year, in addition to "
                "public holidays. New employees receive a share of this allowance based on their start date.",
                "Unused annual leave can be carried over into the next year, up to a maximum of 10 days. Carried "
                "over days must be used by 31 March, after which they expire.",
                "Sick leave",
                "Employees receive 12 days of paid sick leave per year. A doctor's note is only needed for "
                "absences longer than three consecutive working days.",
                "Parental leave",
                "Primary caregivers receive 26 weeks of fully paid parental leave and secondary caregivers "
                "receive 8 weeks. Parental leave can be taken at any point in the first year after a birth or "
                "adoption.",
            ],
            [
                "Expenses and travel",
                "Northwind Labs reimburses reasonable costs that you incur for work. Submit every expense claim, "
                "with a receipt, in the finance portal within 45 days of the purchase. Claims submitted later are "
                "not reimbursed.",
                "Any single expense above 500 US dollars needs approval from your manager before you spend the "
                "money. Book flights and hotels through the company travel portal so that they are paid directly.",
                "Economy class is the standard for flights. Flights longer than eight hours may be booked in "
                "premium economy. When you travel, a daily meal allowance of 60 US dollars covers food; you do "
                "not need receipts for meals within this allowance.",
                "Learning budget",
                "Every employee has a learning budget of 1,500 US dollars per year for courses, books and "
                "conferences.",
            ],
            [
                "Security",
                "Keep your work laptop's disk encryption and automatic updates switched on. Multi-factor "
                "authentication is required for every company account. Never share passwords; use the company "
                "password manager.",
                "If you suspect a security incident, such as a lost laptop, a phishing email you clicked, or "
                "data sent to the wrong person, report it to the security team within one hour on the "
                "#security-incidents channel. Reporting quickly matters more than knowing every detail.",
                "Code of conduct",
                "We expect everyone to treat colleagues, customers and partners with respect. Harassment and "
                "discrimination are not tolerated. You can raise a concern with your manager, with the People "
                "team, or anonymously through the ethics hotline. Retaliation against anyone who raises a "
                "concern in good faith is itself a serious breach of this code.",
            ],
        ],
    },
]
