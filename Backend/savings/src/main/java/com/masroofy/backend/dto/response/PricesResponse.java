package com.masroofy.backend.dto.response;

import java.time.LocalDate;
import java.time.LocalDateTime;
import java.util.List;

/** GET /api/prices : the current price of everything, by kind. */
public record PricesResponse(Group gold, Group silver, Group currencies, Group stocks) {

    /** One kind (gold, silver, currencies, stocks). {@code pricedAt} and {@code ounceUsd}: gold and silver only. */
    public record Group(LocalDate date, LocalDateTime pricedAt, Double ounceUsd, String source, List<Item> items) { }

    /** One thing with a price. {@code buy}/{@code sell} are only set for currencies. */
    public record Item(String key, String name, String unit, Double price, Double buy, Double sell, LocalDate date) { }
}
