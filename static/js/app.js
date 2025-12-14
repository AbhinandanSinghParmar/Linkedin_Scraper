function fetchPage() {
    const url = document.getElementById("pageUrl").value
    fetch(`/page/temp?id=1&url=${url}`)
    .then(r => r.json())
    .then(d => alert("Page scraped successfully"))
}

function searchPages() {
    const name = document.getElementById("name").value
    const industry = document.getElementById("industry").value
    const min = document.getElementById("min").value
    const max = document.getElementById("max").value

    fetch(`/pages?name=${name}&industry=${industry}&min_followers=${min}&max_followers=${max}`)
    .then(r => r.json())
    .then(data => {
        const div = document.getElementById("results")
        div.innerHTML = ""
        data.forEach(p => {
            div.innerHTML += `<div class='card'>${p.name} - ${p.followers}</div>`
        })
    })
}
