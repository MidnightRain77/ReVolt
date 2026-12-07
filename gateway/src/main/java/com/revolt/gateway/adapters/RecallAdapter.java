package com.revolt.gateway.adapters;

/**
 * NHTSA recalls (CLAUDE.md §10).
 *
 * <p><b>Recalls are published per make/model/model year, not per VIN.</b> Two cars of the same
 * model year therefore share the lookup, and a result must be read as "this model year has an open
 * battery campaign", never as "this VIN was checked by NHTSA".
 */
public interface RecallAdapter {

  RecallLookup lookup(RecallQuery query);
}
