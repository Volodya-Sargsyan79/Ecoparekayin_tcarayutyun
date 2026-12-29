<template>
    <div class="box">
        <h3 class="title is-5 has-text-centered mb-4">Հերթափոխերի վերաբերյալ տեղեկատվություն</h3>
        <div class="columns is-vcentered mb-4">
            <div class="column is-narrow">
                <div class="field">
                    <label class="label is-small">Ամսաթիվ</label>
                    <div class="control">
                        <input class="input" type="date" v-model="date" />
                    </div>
                </div>
            </div>
            <div class="column is-narrow">
                <div class="field">
                    <label class="label is-small">Տեղամաս</label>

                    <div class="control">
                        <div class="select is-fullwidth">
                            <select
                            v-model="precinct_id"
                            @change="loadRoute"
                            >
                                <option value="">Ընտրել</option>
                                <option
                                    v-for="precinct in $store.state.user.precincts"
                                    :key="precinct.id"
                                    :value="precinct.id"
                                >
                                    {{ precinct.precinct }}
                                </option>
                            </select>
                        </div>
                    </div>
                </div>
            </div>
            <div class="column is-narrow">
                <div class="field">
                    <label class="label is-small">&nbsp;</label>
                    <div class="buttons">
                        <button class="button is-info" @click="search">Որոնել</button>
                        <button class="button is-light" @click="clear">Մաքրել</button>
                    </div>
                </div>
            </div>
        </div>
        <div class="columns">
            <div class="column">
                <div class="field">
                    <InvoiceTable :header="header" :invoice="invoice" routeName="search-shift-detail"/>
                </div>
            </div>
        </div>
        <div v-if="dayInfo.length > 0" class="columns">
            <div class="column">
                <h3 class="title is-5 has-text-centered mb-4">Օրվա վերաբերյալ տեղեկատվություն</h3>
                <div class="box mb-3" v-for="(value, index) in dayInfo" :key="index">
                    <a
                        v-if="value.pdf_file"
                        :href="`http://${$hostname}:8000/media/${value.pdf_file}`"
                        target="_blank"
                        class="button is-link is-small"
                    >
                        📄 Բացել PDF
                    </a>
                </div>
            </div>
        </div>
        <div v-else-if="hasSearched" class="columns">
            <div class="column">
                <h3 class="title is-5 has-text-centered mb-4">Օրվա վերաբերյալ տեղեկատվություն</h3>
                <div class="field">
                    <label class="label">PDF ֆայլ</label>
                    <div class="control">
                        <input
                            ref="pdfInput"
                            type="file"
                            accept=".pdf"
                            @change="form.PDF = $event.target.files[0]"
                        />
                    </div>
                </div>
                <button
                    v-if="form.PDF"
                    type="button"
                    class="button is-primary is-medium"
                    @click="saveDayInfo"
                >
                    Պահպանել
                </button>
            </div>
        </div>
    </div>
</template>

<script>
    import axios from 'axios'
    import InvoiceTable from "../tables/InvoiceTable.vue";
    import { formatDate } from "@/utils/dateFormatter";
    export default {
        name: "SearchShift",
        data() {
            return {
                date: '',
                precinct_id: '',
                dayInfo: [],
                hasSearched: false,
                form: {
                    PDF: null
                }
            }
        },
        components: {
            InvoiceTable
        },
        computed: {
            header() {
                return [
                    "#", 
                    "Սկիզբ",
                    "Ավարտ",
                    "Տեղամաս",
                    "Պետհամարանիշ",
                    "Կողային համար",
                    "Երթուղու համար",
                    "Երթուղու կմ",
                    "Քարտեզ"
                ]
            },
            invoice() {
                const routes = this.$store.state.user.stationshif || []
                return routes.map((item, index) => ({
                    id: item.id,
                    start_shift: formatDate(item.start_shift),
                    end_shift: formatDate(item.end_shift),
                    precinct: item.precinct,
                    car_number: item.car_number,
                    board_number: item.board_number,
                    route_number: item.route_number,
                    route_length: item.route_length,
                    image: item.thumbnail
                }))
            }
        },
        methods: {
            async search() {
                if (!this.precinct_id || !this.date) {
                    alert('Խնդրում ենք ընտրել ամսաթիվը և տեղամասը։')
                    return
                }
                try {
                    const [shiftRes, dayInfoRes] = await Promise.all([
                        axios.get('/api/ecopatrol/filterstationshift/', {
                            params: {
                                id: this.precinct_id || undefined,
                                date_from: this.date || undefined,
                                date_to: this.date || undefined,
                            }
                        }),
                        axios.get('/api/ecopatrol/getshiftdayinfo/', {
                            params: {
                                id: this.precinct_id || undefined,
                                date: this.date || undefined,
                            }
                        })
                    ])
                    this.$store.state.user.stationshif = shiftRes.data
                    this.dayInfo = dayInfoRes.data
                    this.hasSearched = true
                } catch (err) {
                    console.error(err)
                }
            },
            async saveDayInfo() {
                if (!this.form.PDF) {
                    alert('Խնդրում ենք ընտրել PDF ֆայլ։')
                    return
                }
                if (!this.precinct_id || !this.date) {
                    alert('Խնդրում ենք ընտրել ամսաթիվը և տեղամասը։')
                    return
                }

                const formData = new FormData()
                formData.append('precinct', this.precinct_id)
                formData.append('registration_day', this.date)
                formData.append('PDF', this.form.PDF)

                try {
                    await axios.post('/api/ecopatrol/addshiftdayinfo/', formData)
                    const res = await axios.get('/api/ecopatrol/getshiftdayinfo/', {
                        params: {
                            id: this.precinct_id,
                            date: this.date,
                        }
                    })
                    this.dayInfo = res.data
                    this.form.PDF = null
                    if (this.$refs.pdfInput) {
                        this.$refs.pdfInput.value = ''
                    }
                } catch (err) {
                    alert(
                        err.response?.data?.error ||
                        'Տեղի է ունեցել սխալ։'
                    )
                    console.error(err)
                }
            },
            clear() {
                this.date = ''
                this.precinct_id = ''
                this.dayInfo = []
                this.hasSearched = false
                this.form.PDF = null
            }
        }
    };
</script>
