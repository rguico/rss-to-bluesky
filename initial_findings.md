# RSS to Bluesky — Initial Findings

**Recommendation** — Use AWS Lambda to check each feed about every 30 minutes. Contact Bluesky only to publish new entries or recover an earlier delivery. Budget for a paid AWS account.

## OnAllBands feed findings

Use [the native WordPress feed](https://www.onallbands.com/feed/). The December 29, 2026 snapshot contains
10 articles dated December 14–29. Each has a distinct WordPress GUID and a direct article URL. Use the GUID
for deduplication and the URL for readers. The follow.it sample has 20 articles but uses tracking URLs.

WordPress provides the author, categories, publication date, HTML excerpt and full HTML content.
Neither the RSS document nor the HTTP headers advertise a WebSub hub. Poll every 30 minutes.

The response includes ETag and Last-Modified. The reader sends both validators on subsequent requests
within the same process. The live check returned HTTP 304 on the first conditional request.
Both validators matched the original response. See [saved headers](pages/wordpress-check.aoVBebzS/1.headers).
Persist validators alongside feed state when adding storage.

## Architecture

1. Use EventBridge Scheduler with `rate(30 minutes)` and feed ID `onallbands`.
2. Lambda loads the feed configuration, fetches the feed, and checks entries against DynamoDB.
3. If there are no unpublished entries, stop without calling Bluesky. This includes unchanged feeds and edits to previously published items. When work is pending, retrieve credentials from SSM Parameter Store as needed and publish the oldest unseen entries first.
4. Lambda records each successful post's URI in DynamoDB and logs outcomes to CloudWatch.

Start without API Gateway, a queue, or a custom VPC. For multiple accounts, give each feed its own schedule and configuration. For example:

```yaml
feeds:
  - id: onallbands
    url: https://www.onallbands.com/feed/
    bluesky_handle: example.bsky.social
    password_parameter: /rss-to-bluesky/onallbands/password
    max_posts: 3
```

## Monthly cost estimate

On a paid AWS account, **Lambda and Scheduler together cost about $0.02 per month per feed** before any free allowances. This estimate uses US East (N. Virginia) x86 rates, 256 MB of memory, and three seconds per invocation. Polling twice an hour gives 48 feed checks per day, or 1,440 over 30 days. Bluesky activity depends on new entries and retries.

| Resource | Monthly usage | Estimated charge |
| --- | ---: | ---: |
| [Lambda requests](https://aws.amazon.com/lambda/pricing/) | 1,440 at $0.20 per million | $0.00029 |
| [Lambda compute](https://aws.amazon.com/lambda/pricing/) | 1,080 GB-seconds at $0.0000166667 each | $0.01800 |
| [EventBridge Scheduler](https://aws.amazon.com/eventbridge/pricing/) | 1,440 at $1 per million | $0.00144 |

The estimate excludes [DynamoDB](https://aws.amazon.com/dynamodb/pricing/) reads, writes and storage, logging, data transfer, and extra recovery runs. Use on-demand DynamoDB capacity and standard [Parameter Store](https://aws.amazon.com/systems-manager/pricing/) parameters at standard throughput. Any remaining monthly service allowances may lower the bill.

Avoid NAT Gateway charges by keeping Lambda outside a customer-managed VPC. Set CloudWatch log retention to 7–14 days, avoid logging full feeds, and configure a $1 budget alert. An alert does not cap spending.

## Publishing reliability

### Prevent duplicate posts

Use the feed ID and entry ID as the DynamoDB key. Prefer the RSS GUID or Atom ID, then the canonical article URL, then a stable hash of identifying fields. Check how the feed handles reused IDs. Publication timestamps alone can miss backdated or reordered articles.

Conditionally claim each entry as pending before posting. After success, save the Bluesky URI, publication time, and published status. If Bluesky accepts a post but Lambda times out before saving the URI, reconcile the pending entry against the account's posts before retrying. Test this failure explicitly.

For one feed, reserve Lambda concurrency of one to prevent overlapping runs. For multiple feeds, allow parallel execution and use per-feed locks.

### Control startup and recovery

| Startup mode | Behavior |
| --- | --- |
| `skip_existing` (default) | Mark existing entries as seen without publishing them. |
| `latest` | Publish only the newest entry and skip the rest. |
| `backfill` | Publish a configured number of recent entries. |

Limit publishing to three posts per run. Persist any remaining backlog and schedule a separate retry so delivery can finish without another feed update. An outage longer than the feed's retained history can cause permanent gaps.

### Handle feed and network failures

Use a mature parser for malformed XML, embedded HTML, missing dates, and relative URLs. Set HTTP timeouts and use conditional requests with `ETag` and `Last-Modified`. Retry transient failures with exponential backoff and respect HTTP 429 retry instructions. Log failures without exposing credentials or tokens.

## Bluesky considerations

- Store a dedicated app password per account as an SSM `SecureString`. Identify the account as automated.
- Authenticate only when needed. Reuse and refresh sessions where practical. Feed checks require no Bluesky session.
- Start with a headline and clickable article URL. Reserve space for the entire URL within the 300-grapheme limit and use rich-text facets for links. Add [external preview cards](https://docs.bsky.app/docs/advanced-guides/posts) later.

## Proposed implementation

The local reader uses Python’s standard library and unittest. Consider `atproto`, `boto3` and AWS SAM for deployment.

For the first release, implement one feed with 30-minute polling, durable deduplication, safe startup, capped publishing, and success and failure logs. Include a local dry run that previews fixture entries without credentials or live posts. Verify that unchanged feeds with no backlog make zero Bluesky calls. Test duplicate entries, malformed feeds, long headlines, rate limits, and interrupted publishing with simulated responses.

Defer image previews, custom templates, article filters, and advanced monitoring until the basic publishing workflow is reliable.
