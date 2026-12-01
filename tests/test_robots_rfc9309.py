"""
tests/test_robots_rfc9309.py
Cases for the RFC 9309 robots.txt checker that the older suites do not cover.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import crawler


class TestRobotsRFC9309(unittest.TestCase):
    def check(self, robots, url):
        return crawler._build_robots_checker(robots, "https://example.com")(url)

    def test_allow_wins_a_tie(self):
        robots = "User-agent: *\nDisallow: /page\nAllow: /page\n"
        self.assertTrue(self.check(robots, "/page"))

    def test_longest_match_wins_regardless_of_order(self):
        robots = "User-agent: *\nAllow: /shop/sale/\nDisallow: /shop/\n"
        self.assertTrue(self.check(robots, "/shop/sale/item"))
        self.assertFalse(self.check(robots, "/shop/other"))

    def test_groups_for_the_same_agent_are_combined(self):
        robots = ("User-agent: BoostItLocal\nDisallow: /a/\n\n"
                  "User-agent: *\nDisallow: /\n\n"
                  "User-agent: boostitlocal\nDisallow: /b/\n")
        self.assertFalse(self.check(robots, "/a/x"))
        self.assertFalse(self.check(robots, "/b/x"))
        self.assertTrue(self.check(robots, "/c/x"))   # the '*' group does not apply

    def test_shared_group_for_several_agents(self):
        robots = "User-agent: Googlebot\nUser-agent: BoostItLocal\nDisallow: /shared/\n"
        self.assertFalse(self.check(robots, "/shared/page"))

    def test_query_string_and_dollar_anchor(self):
        robots = "User-agent: *\nDisallow: /*?sort=\nDisallow: /*.json$\n"
        self.assertFalse(self.check(robots, "https://example.com/list?sort=asc&page=2"))
        self.assertTrue(self.check(robots, "https://example.com/list?page=2"))
        # Patterns are literal apart from * and $: "?sort=" does not match "&sort=".
        self.assertTrue(self.check(robots, "https://example.com/list?page=2&sort=asc"))
        self.assertFalse(self.check(robots, "/api/data.json"))
        self.assertTrue(self.check(robots, "/api/data.json?v=2"))

    def test_robots_txt_itself_and_empty_disallow(self):
        robots = "User-agent: *\nDisallow: /\n"
        self.assertTrue(self.check(robots, "/robots.txt"))
        self.assertTrue(self.check("User-agent: *\nDisallow:\n", "/anything"))

    def test_non_ascii_paths_match_encoded_and_raw(self):
        robots = "User-agent: *\nDisallow: /café/\n"
        self.assertFalse(self.check(robots, "/café/menu"))
        self.assertFalse(self.check(robots, "/caf%C3%A9/menu"))

    def test_no_rules_or_garbage_allows(self):
        self.assertTrue(self.check("", "/x"))
        self.assertTrue(self.check("this is not robots.txt\n:::\n", "/x"))
        self.assertTrue(self.check("Disallow: /x\n", "/x"))   # rule outside any group


if __name__ == "__main__":
    unittest.main()
