"""Build a JavaScript or Java repo of 40 commits where commit 27 silently breaks rounding.

Usage: python make_js_java_repos.py js|java <dest>   (prints the culprit sha)
"""

import sys
from pathlib import Path

from make_regression_repo import commit, sh

JS = {
    "package.json": '{\n  "name": "shop",\n  "version": "1.0.0",\n  "type": "module",\n  "scripts": { "test": "vitest run" },\n'
    '  "devDependencies": { "vitest": "^3.2.0" }\n}\n',
    ".gitignore": "node_modules/\n",
    "src/price.js": "/** Price in cents after a percentage discount, rounded half up. */\n"
    "export function discount(cents, percent) {\n  return Math.floor((cents * (100 - percent) + 50) / 100);\n}\n",
    "test/price.test.js": "import { expect, test } from 'vitest';\nimport { discount } from '../src/price.js';\n\n"
    "test('ten percent', () => {\n  expect(discount(1000, 10)).toBe(900);\n});\n",
}
JS_BAD = {
    "src/price.js": "/** Price in cents after a percentage discount. */\n"
    "export function discount(cents, percent) {\n  return Math.trunc((cents * (100 - percent)) / 100);\n}\n"
}
JAVA_HEAD = "package shop;\n\npublic final class Price {\n    private Price() {}\n\n"
JAVA = {
    "pom.xml": """<project xmlns="http://maven.apache.org/POM/4.0.0">
  <modelVersion>4.0.0</modelVersion>
  <groupId>shop</groupId><artifactId>shop</artifactId><version>1</version>
  <properties>
    <maven.compiler.release>17</maven.compiler.release>
    <project.build.sourceEncoding>UTF-8</project.build.sourceEncoding>
  </properties>
  <dependencies>
    <dependency>
      <groupId>org.junit.jupiter</groupId><artifactId>junit-jupiter</artifactId><version>5.11.4</version><scope>test</scope>
    </dependency>
  </dependencies>
  <build><plugins><plugin>
    <groupId>org.apache.maven.plugins</groupId><artifactId>maven-surefire-plugin</artifactId><version>3.5.2</version>
  </plugin></plugins></build>
</project>
""",
    ".gitignore": "target/\n",
    "src/main/java/shop/Price.java": JAVA_HEAD
    + "    /** Price in cents after a percentage discount, rounded half up. */\n"
    "    public static long discount(long cents, int percent) {\n        return (cents * (100 - percent) + 50) / 100;\n    }\n}\n",
    "src/test/java/shop/PriceTest.java": "package shop;\n\nimport static org.junit.jupiter.api.Assertions.assertEquals;\n\n"
    "import org.junit.jupiter.api.Test;\n\nclass PriceTest {\n    @Test\n    void tenPercent() {\n"
    "        assertEquals(900, Price.discount(1000, 10));\n    }\n}\n",
}
JAVA_BAD = {
    "src/main/java/shop/Price.java": JAVA_HEAD + "    /** Price in cents after a percentage discount. */\n"
    "    public static long discount(long cents, int percent) {\n        return (long) (cents * (1 - percent / 100.0));\n    }\n}\n"
}


def put(dest: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        (dest / name).parent.mkdir(parents=True, exist_ok=True)
        (dest / name).write_text(text)


def main() -> None:
    good, bad = {"js": (JS, JS_BAD), "java": (JAVA, JAVA_BAD)}[sys.argv[1]]
    dest = Path(sys.argv[2])
    dest.mkdir(parents=True)
    sh(dest, "git", "init", "-q", "-b", "main")
    put(dest, good)
    commit(dest, "Initial pricing module", 0)
    culprit = ""
    for i in range(1, 40):
        put(dest, {"CHANGELOG.md": "".join(f"- change {n}\n" for n in range(1, i + 1))})
        if i == 27:
            put(dest, bad)
            culprit = commit(dest, "Simplify discount math", i)
        else:
            commit(dest, f"Update changelog ({i})", i)
    print(culprit)


if __name__ == "__main__":
    main()
