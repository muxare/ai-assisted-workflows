package billing

import "example.com/shop/internal/domain"
import gone "example.com/shop/internal/missing"

var Total = domain.Order{}.Total
var _ = gone.X
