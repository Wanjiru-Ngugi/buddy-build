// Package junit turns a JUnit XML document into a flat list of test cases.
package junit

import (
	"encoding/xml"
	"errors"
	"fmt"
	"io"
)

// Status values stored for each test case.
const (
	StatusPassed  = "passed"
	StatusFailed  = "failed"
	StatusSkipped = "skipped"
)

// TestCase is one parsed test result.
type TestCase struct {
	// TestID is the stable key "suite::name" that identifies a test across runs.
	TestID      string
	Name        string
	Suite       string
	Status      string
	DurationSec float64
	Message     string
}

type testSuites struct {
	Suites []testSuite `xml:"testsuite"`
}

type testSuite struct {
	Name   string      `xml:"name,attr"`
	Cases  []testCase  `xml:"testcase"`
	Nested []testSuite `xml:"testsuite"`
}

type testCase struct {
	Name      string    `xml:"name,attr"`
	ClassName string    `xml:"classname,attr"`
	Time      float64   `xml:"time,attr"`
	Failure   *problem  `xml:"failure"`
	Error     *problem  `xml:"error"`
	Skipped   *struct{} `xml:"skipped"`
}

type problem struct {
	Message string `xml:"message,attr"`
	Text    string `xml:",chardata"`
}

// MakeTestID builds the stable test key. Every parser must build it the same way.
func MakeTestID(suite, name string) string {
	if suite == "" {
		return name
	}
	return suite + "::" + name
}

// Parse reads a JUnit XML document. The root can be <testsuites> or <testsuite>.
func Parse(r io.Reader) ([]TestCase, error) {
	dec := xml.NewDecoder(r)
	var suites []testSuite
	for {
		tok, err := dec.Token()
		if errors.Is(err, io.EOF) {
			return nil, errors.New("junit: no <testsuites> or <testsuite> element found")
		}
		if err != nil {
			return nil, fmt.Errorf("junit: %w", err)
		}
		start, ok := tok.(xml.StartElement)
		if !ok {
			continue
		}
		switch start.Name.Local {
		case "testsuites":
			var root testSuites
			if err := dec.DecodeElement(&root, &start); err != nil {
				return nil, fmt.Errorf("junit: %w", err)
			}
			suites = root.Suites
		case "testsuite":
			var s testSuite
			if err := dec.DecodeElement(&s, &start); err != nil {
				return nil, fmt.Errorf("junit: %w", err)
			}
			suites = []testSuite{s}
		default:
			return nil, fmt.Errorf("junit: unexpected root element <%s>", start.Name.Local)
		}
		break
	}

	var out []TestCase
	for _, s := range suites {
		out = collect(out, s)
	}
	return out, nil
}

func collect(out []TestCase, s testSuite) []TestCase {
	for _, c := range s.Cases {
		suite := c.ClassName
		if suite == "" {
			suite = s.Name
		}
		tc := TestCase{
			TestID:      MakeTestID(suite, c.Name),
			Name:        c.Name,
			Suite:       suite,
			Status:      StatusPassed,
			DurationSec: c.Time,
		}
		switch {
		case c.Failure != nil:
			tc.Status = StatusFailed
			tc.Message = message(c.Failure)
		case c.Error != nil:
			tc.Status = StatusFailed
			tc.Message = message(c.Error)
		case c.Skipped != nil:
			tc.Status = StatusSkipped
		}
		out = append(out, tc)
	}
	for _, n := range s.Nested {
		out = collect(out, n)
	}
	return out
}

func message(p *problem) string {
	if p.Message != "" {
		return p.Message
	}
	return p.Text
}
