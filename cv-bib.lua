-- Builds CV sections from the site's BibTeX files at render time.
--
--   ::: {.cv-pubs bib="works.bib" types="article"}
--   :::
--     -> numbered citation list (newest first) for the given BibTeX entry types
--
--   ::: {.cv-bib-summary bib="mentoring.bib" field="howpublished"}
--   :::
--     -> bullet list counting entries per value of the given field
--
-- Entries are parsed directly (not via pandoc's BibTeX reader) so titles keep
-- the exact capitalization recorded in the .bib file.

local stringify = pandoc.utils.stringify

local function read_file(name)
  local candidates = { name }
  if quarto and quarto.project and quarto.project.directory then
    table.insert(candidates, pandoc.path.join({ quarto.project.directory, name }))
  end
  for _, path in ipairs(candidates) do
    local handle = io.open(path, "r")
    if handle then
      local content = handle:read("a")
      handle:close()
      return content
    end
  end
  error("cv-bib.lua: could not read bibliography file '" .. name .. "'")
end

-- Reads a brace- or quote-delimited (or bare) field value starting at pos.
local function read_value(text, pos)
  local opener = text:sub(pos, pos)
  if opener == "{" then
    local depth, i = 0, pos
    while i <= #text do
      local ch = text:sub(i, i)
      if ch == "\\" then
        i = i + 1
      elseif ch == "{" then
        depth = depth + 1
      elseif ch == "}" then
        depth = depth - 1
        if depth == 0 then return text:sub(pos + 1, i - 1), i + 1 end
      end
      i = i + 1
    end
    error("cv-bib.lua: unbalanced braces in bibliography")
  elseif opener == '"' then
    local close = text:find('"', pos + 1, true)
    if not close then error("cv-bib.lua: unterminated quoted value in bibliography") end
    return text:sub(pos + 1, close - 1), close + 1
  end
  local value = text:match("^[^,}%s]+", pos) or ""
  return value, pos + #value
end

local function parse_bibtex(text)
  local entries = {}
  local pos = 1
  while true do
    local start, stop, kind, key = text:find("\n@(%a+)%s*{%s*([^,%s]+)%s*,", pos)
    if not start then break end
    local entry = { kind = kind:lower(), key = key, fields = {}, order = #entries + 1 }
    pos = stop + 1
    while true do
      local _, name_end, name = text:find("^%s*([%w_-]+)%s*=%s*", pos)
      if not name then break end
      local value
      value, pos = read_value(text, name_end + 1)
      entry.fields[name:lower()] = value
      pos = text:find("[^%s,]", pos) or (#text + 1)
    end
    table.insert(entries, entry)
  end
  return entries
end

local load_cache = {}
local function load_entries(name)
  if not load_cache[name] then
    -- Leading newline lets the entry pattern match an entry on the first line.
    load_cache[name] = parse_bibtex("\n" .. read_file(name))
  end
  return load_cache[name]
end

local greek = {
  alpha = "α", beta = "β", gamma = "γ", delta = "δ", epsilon = "ε", kappa = "κ",
  lambda = "λ", mu = "μ", sigma = "σ", omega = "ω", Delta = "Δ", Sigma = "Σ",
}

-- Converts a LaTeX-flavoured field value to pandoc inlines.
local function to_inlines(value)
  if not value or value == "" then return pandoc.Inlines({}) end
  local doc = pandoc.read(value, "latex")
  local inlines = pandoc.utils.blocks_to_inlines(doc.blocks)
  return inlines:walk({
    Math = function(el)
      local name = el.text:match("^%s*\\(%a+)%s*$")
      return pandoc.Str(name and greek[name] or el.text)
    end,
  })
end

local function plain(value)
  return stringify(to_inlines(value))
end

local function split_authors(value)
  local authors = {}
  local normalized = (" " .. value:gsub("%s+", " ") .. " ")
  local pos = 1
  while true do
    local start, stop = normalized:find(" and ", pos, true)
    local piece = normalized:sub(pos, (start or 0) - 1)
    piece = piece:gsub("^%s+", ""):gsub("%s+$", "")
    if piece ~= "" then table.insert(authors, piece) end
    if not start then break end
    pos = stop
  end
  return authors
end

local function author_inlines(value, highlight)
  local out = pandoc.Inlines({})
  local authors = split_authors(value or "")
  local et_al = false
  if authors[#authors] == "others" then
    et_al = true
    table.remove(authors)
  end
  for i, author in ipairs(authors) do
    if i > 1 then
      local last = (i == #authors) and not et_al
      out:extend({ pandoc.Str(last and ", & " or ", ") })
    end
    local name = plain(author)
    if highlight and name:match("^" .. highlight .. "%f[%W]") then
      out:insert(pandoc.Strong({ pandoc.Str(name) }))
    else
      out:insert(pandoc.Str(name))
    end
  end
  if et_al then out:insert(pandoc.Str(", et al.")) end
  return out
end

local function nonzero(value)
  if not value or value == "" or value == "0" then return nil end
  return (value:gsub("%-%-", "–"))
end

local function ends_with_punctuation(inlines)
  return stringify(inlines):match("[%.%?!]$") ~= nil
end

local function sentence(out, inlines)
  if #inlines == 0 then return end
  out:insert(pandoc.Space())
  out:extend(inlines)
  if not ends_with_punctuation(inlines) then out:insert(pandoc.Str(".")) end
end

local function citation(entry, highlight)
  local f = entry.fields
  local out = author_inlines(f.author, highlight)
  local year = (f.year or ""):match("%d%d%d%d")
  if year then out:extend({ pandoc.Space(), pandoc.Str("(" .. year .. ").") }) end

  local title = to_inlines(f.title)
  local container = to_inlines(f.journal or f.booktitle)
  local standalone = entry.kind == "book" or (entry.kind == "misc" and #container == 0)
  sentence(out, standalone and pandoc.Inlines({ pandoc.Emph(title) }) or title)

  if #container > 0 then
    local source = pandoc.Inlines({})
    if entry.kind == "inbook" then source:extend({ pandoc.Str("In"), pandoc.Space() }) end
    source:insert(pandoc.Emph(container))
    local volume, issue, pages = nonzero(f.volume), nonzero(f.number), nonzero(f.pages)
    if volume then
      source:extend({ pandoc.Str(","), pandoc.Space(), pandoc.Emph({ pandoc.Str(volume) }) })
      if issue then source:insert(pandoc.Str("(" .. issue .. ")")) end
    end
    if pages then source:extend({ pandoc.Str(","), pandoc.Space(), pandoc.Str(pages) }) end
    sentence(out, source)
  end

  if entry.kind ~= "article" then sentence(out, to_inlines(f.publisher)) end
  sentence(out, to_inlines(f.note))

  local href = f.doi and f.doi ~= "" and ("https://doi.org/" .. f.doi) or f.url
  if href and href ~= "" then
    out:extend({ pandoc.Space(), pandoc.Link({ pandoc.Str(href) }, href, "", pandoc.Attr("", { "cv-pub-link" })) })
  end
  return out
end

local function wanted_kinds(spec)
  local kinds = {}
  for kind in (spec or ""):gmatch("[%a]+") do kinds[kind:lower()] = true end
  return kinds
end

local function publications(div)
  local bib = div.attributes.bib or "works.bib"
  local kinds = wanted_kinds(div.attributes.types)
  local highlight = div.attributes.highlight or "Goller"
  local selected = {}
  for _, entry in ipairs(load_entries(bib)) do
    if kinds[entry.kind] then table.insert(selected, entry) end
  end
  if #selected == 0 then
    error("cv-bib.lua: no '" .. (div.attributes.types or "") .. "' entries found in " .. bib)
  end
  table.sort(selected, function(a, b)
    local ya, yb = tonumber((a.fields.year or ""):match("%d+")) or 0, tonumber((b.fields.year or ""):match("%d+")) or 0
    if ya ~= yb then return ya > yb end
    return a.order < b.order
  end)
  local items = {}
  for _, entry in ipairs(selected) do
    table.insert(items, { pandoc.Plain(citation(entry, highlight)) })
  end
  local label = div.attributes.label or "entries"
  local count = pandoc.Para({ pandoc.Str(#selected .. " " .. label .. ", newest first.") })
  return pandoc.Div({
    pandoc.Div({ count }, pandoc.Attr("", { "cv-pub-count" })),
    pandoc.OrderedList(items),
  }, pandoc.Attr(div.identifier, { "cv-pub-list" }))
end

local function summary(div)
  local bib = div.attributes.bib or "mentoring.bib"
  local field = div.attributes.field or "howpublished"
  local counts, order = {}, {}
  for _, entry in ipairs(load_entries(bib)) do
    local value = plain(entry.fields[field])
    if value ~= "" then
      if not counts[value] then
        counts[value] = 0
        table.insert(order, value)
      end
      counts[value] = counts[value] + 1
    end
  end
  if #order == 0 then
    error("cv-bib.lua: no '" .. field .. "' values found in " .. bib)
  end
  local items = {}
  for _, value in ipairs(order) do
    table.insert(items, { pandoc.Plain({
      pandoc.Strong({ pandoc.Str(value .. ":") }),
      pandoc.Space(),
      pandoc.Str(counts[value] .. " " .. (counts[value] == 1 and "record" or "records")),
    }) })
  end
  return pandoc.Div({ pandoc.BulletList(items) }, pandoc.Attr(div.identifier, { "cv-bib-summary" }))
end

function Div(div)
  if div.classes:includes("cv-pubs") then return publications(div) end
  if div.classes:includes("cv-bib-summary") then return summary(div) end
end
