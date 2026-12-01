// Package domain says "import fake" in a comment.
package domain

import (
	"github.com/gin-gonic/gin"
	b "example.com/shop/internal/billing"
)

type Order struct{ Total int }

type Repo interface{ Get(id string) Order }

type (
	ID     string
	Line   struct{ Qty int }
	Pricer interface{ Price() int }
)

type Alias = Order

func Handler(c *gin.Context) { _ = b.Total }
