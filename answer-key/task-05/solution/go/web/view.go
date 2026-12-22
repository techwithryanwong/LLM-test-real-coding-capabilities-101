package web

import (
	"fmt"
	"html"
	"strings"

	"bench/task05/model"
)

// Render turns store state into the task board HTML.
func Render(tasks []model.Task, errMsg string) string {
	var b strings.Builder
	b.WriteString(`<div data-task-board="true">`)
	if errMsg != "" {
		fmt.Fprintf(&b, `<div role="alert" data-store-error="true">%s</div>`, html.EscapeString(errMsg))
	}
	if len(tasks) == 0 {
		b.WriteString(`<p data-empty-state="true">No tasks yet.</p>`)
	} else {
		b.WriteString(`<ul>`)
		for _, task := range tasks {
			checked := ""
			if task.Done {
				checked = ` checked`
			}
			fmt.Fprintf(&b, `<li data-task-id="%d">`, task.ID)
			fmt.Fprintf(&b, `<input type="checkbox" data-task-toggle="%d"%s>`, task.ID, checked)
			fmt.Fprintf(&b, `<span data-task-title="%d">%s</span>`, task.ID, html.EscapeString(task.Title))
			fmt.Fprintf(&b, `<span data-task-notes="%d">%s</span>`, task.ID, html.EscapeString(task.Notes))
			b.WriteString(`</li>`)
		}
		b.WriteString(`</ul>`)
	}
	b.WriteString(`</div>`)
	return b.String()
}
