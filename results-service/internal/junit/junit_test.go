package junit

import (
	"strings"
	"testing"
)

const sample = `<?xml version="1.0"?>
<testsuites>
  <testsuite name="pytest">
    <testcase classname="tests.test_auth" name="test_login" time="0.5"/>
    <testcase classname="tests.test_auth" name="test_logout" time="0.1"><failure message="boom">trace</failure></testcase>
    <testcase classname="tests.test_auth" name="test_slow" time="2"><skipped message="later"/></testcase>
    <testcase name="test_no_class" time="0.2"><error message="crashed"/></testcase>
  </testsuite>
</testsuites>`

func TestParse(t *testing.T) {
	got, err := Parse(strings.NewReader(sample))
	if err != nil {
		t.Fatal(err)
	}
	if len(got) != 4 {
		t.Fatalf("want 4 cases, got %d", len(got))
	}
	want := []struct{ id, status string }{
		{"tests.test_auth::test_login", StatusPassed},
		{"tests.test_auth::test_logout", StatusFailed},
		{"tests.test_auth::test_slow", StatusSkipped},
		{"pytest::test_no_class", StatusFailed},
	}
	for i, w := range want {
		if got[i].TestID != w.id || got[i].Status != w.status {
			t.Errorf("case %d: got %s/%s, want %s/%s", i, got[i].TestID, got[i].Status, w.id, w.status)
		}
	}
	if got[1].Message != "boom" {
		t.Errorf("message = %q, want boom", got[1].Message)
	}
}

func TestParseSingleSuiteRoot(t *testing.T) {
	got, err := Parse(strings.NewReader(`<testsuite name="s"><testcase name="a"/></testsuite>`))
	if err != nil || len(got) != 1 || got[0].TestID != "s::a" {
		t.Fatalf("got %v, %v", got, err)
	}
}

func TestParseRejectsOtherXML(t *testing.T) {
	if _, err := Parse(strings.NewReader(`<html></html>`)); err == nil {
		t.Fatal("want error for non-JUnit XML")
	}
	if _, err := Parse(strings.NewReader(``)); err == nil {
		t.Fatal("want error for empty input")
	}
}
