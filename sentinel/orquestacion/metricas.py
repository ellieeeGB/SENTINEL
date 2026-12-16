from dataclasses import dataclass, field


@dataclass
class PipelineMetrics:
    graphql_requests_seen: int = 0
    graphql_requests_skipped: int = 0
    graphql_empty_bodies: int = 0
    graphql_parse_errors: int = 0
    graphql_payloads_without_posts: int = 0
    posts_extracted_graphql: int = 0
    posts_extracted_dom: int = 0
    posts_unique: int = 0
    posts_deduplicated: int = 0
    posts_flagged_validation: int = 0
    posts_saved: int = 0
    comments_scraped: int = 0
    comment_scrape_errors: int = 0
    posts_comment_scraped: int = 0
    session_invalid: int = 0
    staging_payloads_skipped_size: int = 0
    posts_per_profile: dict[str, int] = field(default_factory=dict)
    posts_per_query: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "graphql_requests_seen": self.graphql_requests_seen,
            "graphql_requests_skipped": self.graphql_requests_skipped,
            "graphql_empty_bodies": self.graphql_empty_bodies,
            "graphql_parse_errors": self.graphql_parse_errors,
            "graphql_payloads_without_posts": self.graphql_payloads_without_posts,
            "posts_extracted_graphql": self.posts_extracted_graphql,
            "posts_extracted_dom": self.posts_extracted_dom,
            "posts_unique": self.posts_unique,
            "posts_deduplicated": self.posts_deduplicated,
            "posts_flagged_validation": self.posts_flagged_validation,
            "posts_saved": self.posts_saved,
            "comments_scraped": self.comments_scraped,
            "comment_scrape_errors": self.comment_scrape_errors,
            "posts_comment_scraped": self.posts_comment_scraped,
            "session_invalid": self.session_invalid,
            "staging_payloads_skipped_size": self.staging_payloads_skipped_size,
            "posts_per_profile": dict(self.posts_per_profile),
            "posts_per_query": dict(self.posts_per_query),
        }

    def summary(self) -> str:
        return (
            f"graphql_seen={self.graphql_requests_seen} "
            f"extracted_gql={self.posts_extracted_graphql} "
            f"unique={self.posts_unique} "
            f"saved={self.posts_saved} "
            f"comments={self.comments_scraped} "
            f"flagged={self.posts_flagged_validation} "
            f"session_invalid={self.session_invalid}"
        )
