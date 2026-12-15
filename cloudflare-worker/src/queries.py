QUERIES = {
    "optimal_record" : """
        MATCH (s:Station {stationCode: $station_code})<-[:CONTAINS_DATA_FOR]-(b:Box)
        WHERE ($date IS NULL OR $date = '' OR (
            date(b.fromDate) <= date($date) + duration({months: toInteger(coalesce($buffer, 0))})
            AND date(b.throughDate) >= date($date) - duration({months: toInteger(coalesce($buffer, 0))})
        ))
        AND b.stationData CONTAINS $target_record_name
        WITH b, apoc.convert.fromJsonMap(b.stationData)[$station_code] AS records
        WHERE records IS NOT NULL
        UNWIND records AS record
        WITH b, record
        WHERE record.recordName = $target_record_name
        RETURN b.id AS boxId, b.boxNum AS boxNum, record
        LIMIT 1
    """,

    "record_fallback": """
        MATCH (b:Box)
        WHERE b.stationData CONTAINS $target_record_name
        WITH b, apoc.convert.fromJsonMap(b.stationData)[$station_code] AS records
        WHERE records IS NOT NULL
        UNWIND records AS record
        WITH b, record
        WHERE record.recordName = $target_record_name
        RETURN b.id AS boxId, b.boxNum as boxNum, record
        LIMIT 1
    """,

    "simple_date": """
        MATCH (b:Box)
        WHERE b.fromDate >= $fromDate 
        AND b.throughDate <= $toDate
        RETURN b.boxNum AS boxNum, 
            b.fromDate AS fromDate, 
            b.throughDate AS throughDate, 
            b.scannedBy AS scannedBy
        ORDER BY b.fromDate ASC;
    """,

    "advanced_search": """
        MATCH (s:Station)<-[:CONTAINS_DATA_FOR]-(b:Box)
        WHERE ($station_code IS NULL OR s.stationCode = $station_code)
            AND b.stationData IS NOT NULL
        
        WITH b, 
            CASE 
                WHEN $station_code IS NOT NULL THEN [$station_code]
                ELSE keys(apoc.convert.fromJsonMap(b.stationData))
            END AS targetStations
        
        UNWIND targetStations AS stCode
        WITH b, stCode, apoc.convert.fromJsonMap(b.stationData)[stCode] AS records
        WHERE records IS NOT NULL
        
        UNWIND records AS record
        WITH b, stCode, record
        WHERE ($pier IS NULL OR record.pier = $pier)
            AND ($orientation IS NULL OR record.orientation = $orientation)
            AND ($period IS NULL OR record.period = $period)
            AND ($gain IS NULL OR record.gain = $gain)
            AND ($from_date IS NULL OR $from_date = '' OR date(substring(toString(record.dateTime), 0, 10)) >= date($from_date))
            AND ($to_date IS NULL OR $to_date = '' OR date(substring(toString(record.dateTime), 0, 10)) <= date($to_date))
          
        RETURN {
            boxNum: b.boxNum,
            boxId: b.id,
            record: {
                recordName: record.recordName,
                stationCode: stCode,
                dateTime: record.dateTime,
                pier: record.pier,
                orientation: record.orientation,
                period: record.period,
                gain: record.gain
            }
        } AS result
        ORDER BY record.dateTime ASC
        LIMIT 100
    """,

    "bg_date_lookup" : """
        MATCH (b:Box) 
        WHERE $station_code IS NOT NULL AND $station_code <> "" AND b.stationData IS NOT NULL
        WITH b, apoc.convert.fromJsonMap(b.stationData)[$station_code] AS records
        WHERE records IS NOT NULL

        UNWIND records AS record

        RETURN  min(record.dateTime) AS EarliestDate,
                max(record.dateTime) AS LatestDate
    """,
    "station_inventory": """
        MATCH (b:Box)
        WHERE b.stationData IS NOT NULL
        WITH apoc.convert.fromJsonMap(b.stationData) AS stationMap
        UNWIND keys(stationMap) AS stCode
        UNWIND stationMap[stCode] AS rec
        RETURN 
            stCode AS stationCode,
            coalesce(rec.pier, 'N/A') AS pier,
            coalesce(rec.period, 'N/A') AS period,
            coalesce(rec.gain, 'N/A') AS gain,
            coalesce(rec.orientation, 'N/A') AS orientation,
            count(*) AS recordCount,
            min(substring(toString(rec.dateTime), 0, 10)) AS earliestDate,
            max(substring(toString(rec.dateTime), 0, 10)) AS latestDate
        ORDER BY stationCode ASC, recordCount DESC
    """
}